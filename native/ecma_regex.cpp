#include "ecma_regex.hpp"
#include "schema_budget.hpp"
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <vector>
#include <openssl/rand.h>
#include <jsoncons/utility/unicode_traits.hpp>
#include <libregexp.h>

namespace {
using blood_mcp_schema_detail::operation_state;
uintptr_t stack_position() noexcept {
#if defined(__GNUC__) || defined(__clang__)
    // Unlike the address of an address-escaped local, the real frame is stable
    // under ASan's fake-stack instrumentation as well as ordinary native builds.
    return reinterpret_cast<uintptr_t>(__builtin_frame_address(0));
#else
    const unsigned char marker = 0;
    return reinterpret_cast<uintptr_t>(&marker);
#endif
}

struct engine_context {
    std::shared_ptr<operation_state> state;
    size_t used = 0;
    size_t polls = 0;
    uintptr_t stack_anchor;
    bool exhausted = false;
    bool compiling = true;
    std::array<uint64_t, 4> key{};
    engine_context() : state(blood_mcp_schema_detail::active_budget
        ? blood_mcp_schema_detail::active_budget->state : std::make_shared<operation_state>()),
        stack_anchor(stack_position()) {}
};

union allocation_header {
    std::max_align_t alignment;
    size_t size;
};

constexpr size_t engine_memory_limit = 16 * 1024 * 1024;
constexpr size_t engine_stack_limit = 512 * 1024;
}

// C hooks never throw through the C engine. Failure is converted into a schema
// evaluation error at the C++ boundary, never into a successful/nonmatching result.
extern "C" void* lre_realloc(void* opaque, void* pointer, size_t size) {
    auto& context = *static_cast<engine_context*>(opaque);
    auto old = pointer ? static_cast<allocation_header*>(pointer) - 1 : nullptr;
    const auto previous = old ? old->size : 0;
    if (!size) {
        context.used -= previous;
        context.state->memory->release(previous);
        std::free(old);
        return nullptr;
    }
    if (size > engine_memory_limit || size > std::numeric_limits<size_t>::max() - sizeof(allocation_header)
        || context.used - previous > engine_memory_limit - size || !context.state->charge(1)) {
        context.exhausted = true;
        return nullptr;
    }
    const auto growth = size > previous ? size - previous : 0;
    if (!context.state->memory->reserve(growth)) { context.exhausted = true; return nullptr; }
    auto next = static_cast<allocation_header*>(std::realloc(old, sizeof(allocation_header) + size));
    if (!next) {
        context.state->memory->release(growth);
        context.exhausted = true;
        return nullptr;
    }
    if (size < previous) context.state->memory->release(previous - size);
    context.used = context.used - previous + size;
    next->size = size;
    return next + 1;
}

extern "C" bool lre_check_stack_overflow(void* opaque, size_t allocation) {
    auto& context = *static_cast<engine_context*>(opaque);
    const auto here = stack_position();
    const auto distance = here > context.stack_anchor ? here - context.stack_anchor : context.stack_anchor - here;
    if (distance > engine_stack_limit || allocation > engine_stack_limit - distance || !context.state->charge(1)) {
        context.exhausted = true;
        return true;
    }
    return false;
}

extern "C" int lre_check_timeout(void* opaque) {
    auto& context = *static_cast<engine_context*>(opaque);
    const size_t amount = context.compiling ? 1 : LRE_INTERRUPT_POLL_INTERVAL;
    if (++context.polls > 1000000 / amount || !context.state->charge(amount)) {
        context.exhausted = true;
        return 1;
    }
    return 0;
}

extern "C" const uint64_t* lre_hash_key(void* opaque) {
    return static_cast<engine_context*>(opaque)->key.data();
}

namespace blood_mcp_regex {
struct regex::compiled {
    std::vector<uint8_t> bytes;
    std::shared_ptr<blood_mcp_schema_detail::memory_budget> memory;
    size_t charged = 0;
    ~compiled() { if (memory) memory->release(charged); }
};

regex::regex(const std::string& pattern) {
    engine_context context;
    if (RAND_bytes(reinterpret_cast<unsigned char*>(context.key.data()), sizeof(context.key)) != 1)
        throw budget_error("Could not initialize ECMAScript regexp hash key");
    int length = 0;
    char error[256]{};
    // JSON Schema 2020-12 uses ECMA-262 Unicode regular expressions, without
    // implicit anchors, global matching, multiline, or case-insensitive flags.
    auto raw = lre_compile(&length, error, sizeof(error), pattern.data(), pattern.size(), LRE_FLAG_UNICODE, &context);
    if (!raw) {
        if (context.exhausted || std::strstr(error, "too many")) throw budget_error("ECMAScript regexp compilation budget exceeded");
        throw syntax_error(std::string("Invalid ECMAScript regexp: ") + error);
    }
    try {
        auto code = std::make_shared<compiled>();
        code->memory = context.state->memory;
        if (!code->memory->reserve(static_cast<size_t>(length))) throw budget_error("ECMAScript regexp memory budget exceeded");
        code->charged = static_cast<size_t>(length);
        code->bytes.assign(raw, raw + length);
        code_ = std::move(code);
    } catch (...) {
        lre_realloc(&context, raw, 0);
        throw;
    }
    lre_realloc(&context, raw, 0);
}

bool regex::search(std::string_view input) const {
    std::u16string utf16;
    const auto converted = jsoncons::unicode_traits::convert(input.data(), input.size(), utf16);
    if (converted.ec != jsoncons::unicode_traits::unicode_errc()) throw syntax_error("Regexp input is not valid UTF-8");
    if (utf16.size() > static_cast<size_t>(std::numeric_limits<int>::max())) throw budget_error("Regexp input length limit exceeded");
    std::array<uint8_t*, 512> captures{};
    engine_context context;
    context.compiling = false;
    // Reserve the first VM quantum even for short matches; subsequent quanta are
    // charged by the engine hook, so many small searches cannot evade the budget.
    if (!context.state->charge(LRE_INTERRUPT_POLL_INTERVAL)) throw budget_error("ECMAScript regexp evaluation work/time budget exceeded");
    const auto result = lre_exec(captures.data(), code_->bytes.data(), reinterpret_cast<const uint8_t*>(utf16.data()),
        0, static_cast<int>(utf16.size()), 1, &context);
    if (result < 0 || context.exhausted) throw budget_error("ECMAScript regexp evaluation work/memory/time budget exceeded");
    return result != 0;
}

bool syntax_valid(std::string_view pattern) {
    try { regex compiled{std::string(pattern)}; return true; }
    catch (const syntax_error&) { return false; }
}
}
