#ifndef BLOOD_MCP_SCHEMA_BUDGET_HPP
#define BLOOD_MCP_SCHEMA_BUDGET_HPP

#include <atomic>
#include <chrono>
#include <cstddef>
#include <memory>
#include <stdexcept>

namespace blood_mcp_schema_detail {
struct memory_budget {
    std::atomic<size_t> used{0};
    bool reserve(size_t amount) noexcept {
        auto current = used.load(std::memory_order_relaxed);
        do {
            if (amount > 64 * 1024 * 1024 - current) return false;
        } while (!used.compare_exchange_weak(current, current + amount, std::memory_order_relaxed));
        return true;
    }
    void release(size_t amount) noexcept { used.fetch_sub(amount, std::memory_order_relaxed); }
};

struct operation_state {
    size_t steps = 0;
    std::chrono::steady_clock::time_point deadline = std::chrono::steady_clock::now() + std::chrono::seconds(2);
    std::shared_ptr<memory_budget> memory = std::make_shared<memory_budget>();
    bool charge(size_t amount) noexcept {
        if (amount > 1000000 - steps) return false;
        steps += amount;
        return std::chrono::steady_clock::now() <= deadline;
    }
};

struct operation_budget;
inline thread_local operation_budget* active_budget = nullptr;

struct operation_budget {
    operation_budget* previous;
    std::shared_ptr<operation_state> state;
    size_t depth = 0;
    operation_budget() : previous(active_budget),
        state(previous ? previous->state : std::make_shared<operation_state>()) {
        active_budget = this;
    }
    ~operation_budget() { active_budget = previous; }
};

struct evaluation_frame {
    operation_budget* budget;
    evaluation_frame() : budget(active_budget) {
        if (!budget) return;
        if (budget->depth >= 512 || !budget->state->charge(1))
            throw std::runtime_error("JSON Schema evaluation depth/work/time budget exceeded");
        ++budget->depth;
    }
    ~evaluation_frame() { if (budget) --budget->depth; }
};
}
#endif
