// Bounded stdio reader: cancellation is read while the Blood application is executing.
// POSIX poll permits prompt, deterministic teardown without closing the host's stdin.
#include <jsoncons/json.hpp>
#include <jsoncons/json_cursor.hpp>
#include <condition_variable>
#include <deque>
#include <mutex>
#include <thread>
#include <unordered_map>
#include <atomic>
#include <cstring>
#include <cerrno>
#include <set>
#include <vector>
#ifndef _WIN32
#include <poll.h>
#include <unistd.h>
#endif

namespace {
using jsoncons::json;
struct io_state {
    std::mutex mutex;
    std::condition_variable changed;
    std::deque<std::string> lines;
    std::unordered_map<std::string,bool> active;
    std::atomic<bool> stop{false};
    bool eof = false;
    bool failed = false;
    size_t limit;
    std::thread reader;
    explicit io_state(size_t n) : limit(n) {}
};

std::string key(const json& id) {
    if (!id.is_string() && !id.is_int64() && !id.is_uint64()) return {};
    return id.to_string();
}

// The reader acts on cancellation before Blood can inspect the queued frame.
// Never let DOM normalization of duplicates or malformed optional fields trigger
// that out-of-band side effect. Bounds and sorted keys avoid untrusted hashing.
bool unambiguous_control(const std::string& line) {
    std::vector<std::set<std::string>> frames;
    size_t nodes = 0;
    jsoncons::json_string_cursor cursor(line, jsoncons::json_options{}.max_nesting_depth(68));
    for (; !cursor.done(); cursor.next()) {
        const auto type = cursor.current().event_type();
        using event = jsoncons::staj_event_type;
        if (type == event::key) {
            if (frames.empty() || !frames.back().insert(cursor.current().get<std::string>()).second) return false;
        } else if (type == event::end_object || type == event::end_array) {
            if (frames.empty()) return false;
            frames.pop_back();
        } else {
            if (++nodes > 32772) return false;
            if (type == event::begin_object || type == event::begin_array) frames.emplace_back();
        }
    }
    return frames.empty();
}

bool alpha(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); }
bool alnum(char c) { return alpha(c) || (c >= '0' && c <= '9'); }
bool meta_key(const std::string& text) {
    size_t start = 0;
    const auto slash = text.find('/');
    if (slash != std::string::npos) {
        if (!slash) return false;
        while (start < slash) {
            auto end = text.find('.', start);
            if (end == std::string::npos || end > slash) end = slash;
            if (end == start || !alpha(text[start]) || !alnum(text[end-1])) return false;
            for (size_t i = start; i < end; ++i) if (!alnum(text[i]) && text[i] != '-') return false;
            start = end + 1;
        }
        if (text[slash-1] == '.') return false;
        start = slash + 1;
    }
    if (start < text.size() && (!alnum(text[start]) || !alnum(text.back()))) return false;
    for (size_t i = start; i < text.size(); ++i) {
        if (!alnum(text[i]) && text[i] != '-' && text[i] != '_' && text[i] != '.') return false;
    }
    return true;
}

bool bounded_params(const json& value, size_t depth, size_t& remaining) {
    // Same root and inclusive budgets as Blood's core_payload_tree(params, 0).
    // Raw duplicate rejection remains in unambiguous_control, not this DOM walk.
    if (depth > 64 || remaining == 0) return false;
    --remaining;
    if (value.is_object()) {
        for (const auto& member : value.object_range())
            if (!bounded_params(member.value(), depth + 1, remaining)) return false;
    } else if (value.is_array()) {
        for (const auto& item : value.array_range())
            if (!bounded_params(item, depth + 1, remaining)) return false;
    }
    return true;
}

bool valid_cancellation(const std::string& line, const json& params) {
    if (!params.is_object() || !params.contains("requestId") || key(params.at("requestId")).empty()) return false;
    size_t remaining = 32768;
    if (!bounded_params(params, 0, remaining)) return false;
    if (params.contains("reason") && !params.at("reason").is_string()) return false;
    if (params.contains("_meta")) {
        const auto& meta = params.at("_meta");
        if (!meta.is_object() || meta.to_string().size() > 1048576) return false;
        for (const auto& member : meta.object_range()) if (!meta_key(member.key())) return false;
        if (meta.contains("io.modelcontextprotocol/subscriptionId") && key(meta.at("io.modelcontextprotocol/subscriptionId")).empty()) return false;
    }
    return unambiguous_control(line);
}

void enqueue(io_state* state, std::string line) {
    auto parsed = json::null();
    try { parsed = json::parse(line); } catch (...) {}
    std::unique_lock<std::mutex> lock(state->mutex);
    if (parsed.is_object() && parsed.contains("jsonrpc") && parsed.at("jsonrpc").is_string() && parsed.at("jsonrpc").as<std::string>() == "2.0") {
        const auto method = parsed.contains("method") && parsed.at("method").is_string() ? parsed.at("method").as<std::string>() : std::string{};
        if (method == "notifications/cancelled" && !parsed.contains("id") && parsed.contains("params")) {
            const auto& params = parsed.at("params");
            bool valid = false;
            try { valid = valid_cancellation(line, params); } catch (...) {}
            if (valid) {
                const auto id = key(params.at("requestId"));
                auto it = state->active.find(id);
                if (it != state->active.end()) it->second = true;
            }
        } else if (parsed.contains("id") && !method.empty()) {
            const auto id = key(parsed.at("id"));
            if (!id.empty()) {
                // Duplicate IDs are rejected without replacing the original cancellation record.
                if (state->active.count(id)) {
                    state->failed = true;
                    state->changed.notify_all();
                    return;
                }
                state->active.emplace(id, false);
            }
        }
    }
    if (state->lines.size() >= 128 || state->active.size() > 256) state->failed = true;
    else state->lines.push_back(std::move(line));
    state->changed.notify_all();
}

void read_loop(io_state* state) noexcept {
#ifndef _WIN32
    try {
        std::string pending;
        char buffer[8192];
        while (!state->stop) {
            pollfd descriptor{STDIN_FILENO, POLLIN, 0};
            int ready = ::poll(&descriptor, 1, 25);
            if (ready < 0 && errno == EINTR) continue;
            if (ready < 0) throw std::runtime_error("stdin poll failed");
            if (!ready) continue;
            auto n = ::read(STDIN_FILENO, buffer, sizeof(buffer));
            if (n < 0 && errno == EINTR) continue;
            if (n < 0) throw std::runtime_error("stdin read failed");
            if (n == 0) {
                std::lock_guard<std::mutex> lock(state->mutex);
                state->eof = true;
                if (!pending.empty()) state->failed = true;
                state->changed.notify_all();
                return;
            }
            for (ssize_t i = 0; i < n; ++i) {
                if (buffer[i] == '\n') {
                    if (!pending.empty() && pending.back() == '\r') pending.pop_back();
                    enqueue(state, std::move(pending));
                    pending.clear();
                } else {
                    if (pending.size() >= state->limit) throw std::runtime_error("stdio message limit exceeded");
                    pending.push_back(buffer[i]);
                }
            }
        }
    } catch (...) {
        std::lock_guard<std::mutex> lock(state->mutex);
        state->failed = true;
        state->changed.notify_all();
    }
#endif
}
}

extern "C" uint64_t blood_mcp_io_start(uint64_t limit) noexcept {
#ifdef _WIN32
    return 0;
#else
    if (!limit || limit > 16777216) return 0;
    try {
        auto state = new io_state(static_cast<size_t>(limit));
        try { state->reader = std::thread(read_loop, state); }
        catch (...) { delete state; return 0; }
        return reinterpret_cast<uint64_t>(state);
    } catch (...) { return 0; }
#endif
}

// -2 is a tick (allows application-driven push); -1 failure; 0 EOF; otherwise length.
extern "C" int64_t blood_mcp_io_read(uint64_t handle, uint8_t* out, size_t capacity) noexcept {
    auto state = reinterpret_cast<io_state*>(handle);
    if (!state) return -1;
    std::unique_lock<std::mutex> lock(state->mutex);
    state->changed.wait_for(lock, std::chrono::milliseconds(25), [&] {
        return state->failed || state->eof || !state->lines.empty();
    });
    if (state->failed) return -1;
    if (state->lines.empty()) return state->eof ? 0 : -2;
    auto line = std::move(state->lines.front());
    state->lines.pop_front();
    if (line.empty() || line.size() > capacity) return -1;
    std::memcpy(out, line.data(), line.size());
    return static_cast<int64_t>(line.size());
}

extern "C" int32_t blood_mcp_io_cancelled(uint64_t handle, const uint8_t* id, size_t length) noexcept {
    auto state = reinterpret_cast<io_state*>(handle);
    if (!state) return 0;
    std::lock_guard<std::mutex> lock(state->mutex);
    auto found = state->active.find(std::string(reinterpret_cast<const char*>(id), length));
    return found != state->active.end() && found->second;
}

extern "C" void blood_mcp_io_finish(uint64_t handle, const uint8_t* id, size_t length) noexcept {
    auto state = reinterpret_cast<io_state*>(handle);
    if (!state) return;
    std::lock_guard<std::mutex> lock(state->mutex);
    state->active.erase(std::string(reinterpret_cast<const char*>(id), length));
}

extern "C" int32_t blood_mcp_io_send(uint64_t handle, const uint8_t* id, size_t id_len,
    const uint8_t* bytes, size_t length) noexcept {
#ifdef _WIN32
    return -1;
#else
    auto state = reinterpret_cast<io_state*>(handle);
    if (!state || length > 67108864 || std::memchr(bytes, '\n', length)) return -1;
    std::string associated(reinterpret_cast<const char*>(id), id_len);
    if (associated.empty()) {
        try {
            auto message = json::parse(std::string(reinterpret_cast<const char*>(bytes), length));
            if (message.is_object() && message.contains("params")) {
                const auto& params = message.at("params");
                if (params.is_object() && params.contains("_meta")) {
                    const auto& meta = params.at("_meta");
                    if (meta.is_object() && meta.contains("io.modelcontextprotocol/subscriptionId"))
                        associated = key(meta.at("io.modelcontextprotocol/subscriptionId"));
                }
            }
        } catch (...) { return -1; }
    }
    std::lock_guard<std::mutex> lock(state->mutex);
    auto found = state->active.find(associated);
    if (found != state->active.end() && found->second) return 0;
    // One lock covers the full frame and its newline, including concurrent application emitters.
    size_t offset = 0;
    while (offset < length) {
        auto n = ::write(STDOUT_FILENO, bytes + offset, length - offset);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return -1;
        offset += static_cast<size_t>(n);
    }
    char newline = '\n';
    ssize_t n;
    do { n = ::write(STDOUT_FILENO, &newline, 1); } while (n < 0 && errno == EINTR);
    return n == 1 ? 0 : -1;
#endif
}

extern "C" void blood_mcp_io_close(uint64_t handle) noexcept {
    auto state = reinterpret_cast<io_state*>(handle);
    if (!state) return;
    state->stop = true;
    if (state->reader.joinable()) state->reader.join();
    delete state;
}
