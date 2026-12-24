#ifndef BLOOD_MCP_ECMA_REGEX_HPP
#define BLOOD_MCP_ECMA_REGEX_HPP

#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>

namespace blood_mcp_regex {
class syntax_error : public std::runtime_error { using std::runtime_error::runtime_error; };
class budget_error : public std::runtime_error { using std::runtime_error::runtime_error; };

// Only QuickJS's regexp/unicode engines are linked. No JavaScript evaluator is present.
class regex {
    struct compiled;
    std::shared_ptr<const compiled> code_;
public:
    explicit regex(const std::string& pattern);
    bool search(std::string_view input) const;
};

bool syntax_valid(std::string_view pattern);
}
#endif
