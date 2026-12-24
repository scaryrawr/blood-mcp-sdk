// Local opt-in regexp adapter. The default retains jsoncons's upstream std::regex behavior.
#ifndef JSONCONS_EXT_JSONSCHEMA_COMMON_REGEX_HPP
#define JSONCONS_EXT_JSONSCHEMA_COMMON_REGEX_HPP
#include <string>
#include <regex>
#include <jsoncons/config/jsoncons_config.hpp>

namespace jsoncons { namespace jsonschema {
#if defined(JSONCONS_SCHEMA_REGEX_TYPE)
using schema_regex = JSONCONS_SCHEMA_REGEX_TYPE;
inline schema_regex compile_schema_regex(const std::string& pattern) { return schema_regex(pattern); }
template<class String> bool schema_regex_search(const String& input, const schema_regex& pattern) {
    return JSONCONS_SCHEMA_REGEX_SEARCH(input, pattern);
}
inline bool schema_regex_valid(jsoncons::string_view pattern) { return JSONCONS_SCHEMA_REGEX_VALID(pattern); }
#else
using schema_regex = std::regex;
inline schema_regex compile_schema_regex(const std::string& pattern) { return schema_regex(pattern, std::regex::ECMAScript); }
template<class String> bool schema_regex_search(const String& input, const schema_regex& pattern) {
    return std::regex_search(input.begin(), input.end(), pattern);
}
inline bool schema_regex_valid(jsoncons::string_view pattern) {
    try { auto compiled = compile_schema_regex(std::string(pattern)); return true; }
    catch (const std::regex_error&) { return false; }
}
#endif
}}
#endif
