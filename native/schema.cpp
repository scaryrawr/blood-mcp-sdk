// JSON Schema 2020-12 validation through jsoncons (Boost Software License 1.0).
// No network/file resolver exists in this binding. No exception crosses the C ABI.
#include "schema_budget.hpp"
#include "ecma_regex.hpp"
#include <algorithm>
#include <cstring>
#include <stdexcept>
#include <string>
#include <vector>
#include <openssl/sha.h>

// Documented opt-in vendor hooks. JSON Schema evaluation and regexp VM work share
// one operation budget; jsoncons still owns all schema/reference semantics.
#define JSONCONS_SCHEMA_EVALUATION_GUARD ::blood_mcp_schema_detail::evaluation_frame mcp_evaluation_frame
#define JSONCONS_SCHEMA_REGEX_TYPE ::blood_mcp_regex::regex
#define JSONCONS_SCHEMA_REGEX_SEARCH(input, re) (re).search(std::string_view((input).data(), (input).size()))
#define JSONCONS_SCHEMA_REGEX_VALID(input) ::blood_mcp_regex::syntax_valid(std::string_view((input).data(), (input).size()))
#include <jsoncons/json.hpp>
#include <jsoncons_ext/jsonschema/jsonschema.hpp>
#undef JSONCONS_SCHEMA_EVALUATION_GUARD
#undef JSONCONS_SCHEMA_REGEX_TYPE
#undef JSONCONS_SCHEMA_REGEX_SEARCH
#undef JSONCONS_SCHEMA_REGEX_VALID

using jsoncons::json;
namespace js = jsoncons::jsonschema;

namespace {
void bounded(const json& value, size_t depth, size_t& nodes, size_t cap) {
    if (depth > 64 || ++nodes > cap) throw std::runtime_error("JSON Schema resource limit exceeded");
    if (value.is_array()) for (const auto& item : value.array_range()) bounded(item, depth + 1, nodes, cap);
    if (value.is_object()) for (const auto& item : value.object_range()) bounded(item.value(), depth + 1, nodes, cap);
}

using resource = std::pair<json, std::string>;

// A resource with its own dialect is validated against that dialect's metaschema,
// not recursively against its parent's. Replace only schema positions in the copy
// used for metaschema validation; never rewrite the compiled schema or instance.
void split_dialects(json& node, const std::string& dialect, std::vector<resource>& resources) {
    if (!node.is_object()) return;
    if (node.contains("$schema") && node.at("$schema").is_string()) {
        auto own = node.at("$schema").as<std::string>();
        if (own != dialect) {
            resources.emplace_back(node, own);
            node = json(jsoncons::json_object_arg);
            return;
        }
    }
    for (auto& item : node.object_range()) {
        auto& child = item.value();
        const auto& key = item.key();
        if (key == "properties" || key == "patternProperties" || key == "$defs" || key == "definitions" || key == "dependentSchemas" || key == "dependencies") {
            if (child.is_object()) for (auto& entry : child.object_range()) {
                if (!entry.value().is_array()) split_dialects(entry.value(), dialect, resources);
            }
        } else if (key == "allOf" || key == "anyOf" || key == "oneOf" || key == "prefixItems" || (key == "items" && child.is_array())) {
            if (child.is_array()) for (auto& entry : child.array_range()) split_dialects(entry, dialect, resources);
        } else if (key == "additionalProperties" || key == "unevaluatedProperties" || key == "items" || key == "contains" || key == "propertyNames" || key == "not" || key == "if" || key == "then" || key == "else" || key == "additionalItems" || key == "unevaluatedItems" || key == "contentSchema") {
            split_dialects(child, dialect, resources);
        }
    }
}

void validate_metaschemas(const json& source) {
    auto dialect = source.is_object() ? source.get_value_or<std::string>("$schema", js::schema_version::draft202012()) : js::schema_version::draft202012();
    std::vector<resource> resources{{source, dialect}};
    blood_mcp_schema_detail::operation_budget budget;
    for (size_t i = 0; i < resources.size(); ++i) {
        auto document = resources[i].first;
        auto own = resources[i].second;
        if (own != js::schema_version::draft202012() && own != js::schema_version::draft201909() && own != js::schema_version::draft7())
            throw std::runtime_error("Unsupported JSON Schema dialect");
        split_dialects(document, own, resources);
        auto meta = js::meta_resolver<json>(jsoncons::uri(own));
        auto validator = js::make_json_schema(meta);
        if (!validator.is_valid(document)) throw std::runtime_error("Invalid JSON Schema");
    }
}

void message(char* out, size_t capacity, const char* text) noexcept {
    if (capacity) {
        const auto n = std::min(capacity - 1, std::strlen(text));
        std::memcpy(out, text, n);
        out[n] = '\0';
    }
}
}

extern "C" int32_t blood_mcp_sha256(const uint8_t* bytes, size_t length, uint8_t* out, size_t capacity) noexcept {
    if (capacity < SHA256_DIGEST_LENGTH) return -1;
    return SHA256(bytes, length, out) ? 0 : -1;
}

// mode 0 checks schema only; mode 1 additionally validates an instance.
// 0 valid, 1 instance mismatch, 2 invalid schema or exhausted evaluation budget.
extern "C" int32_t blood_mcp_schema(const uint8_t* schema, size_t schema_len,
    const uint8_t* instance, size_t instance_len, uint8_t* error, size_t error_len, int32_t mode) noexcept {
    auto output = reinterpret_cast<char*>(error);
    try {
        blood_mcp_schema_detail::operation_budget operation;
        if (schema_len > 262144 || instance_len > 1048576) throw std::runtime_error("Schema or instance byte limit exceeded");
        auto source = json::parse(std::string(reinterpret_cast<const char*>(schema), schema_len));
        size_t count = 0;
        bounded(source, 0, count, 4096);
        auto resolver = [](const jsoncons::uri&) -> json { throw std::runtime_error("Unresolved schema resource; network/filesystem retrieval is disabled"); };
        validate_metaschemas(source);
        auto compiled = js::make_json_schema(source, resolver);
        if (mode == 0) return 0;
        auto value = json::parse(std::string(reinterpret_cast<const char*>(instance), instance_len));
        count = 0;
        bounded(value, 0, count, 32768);
        if (!compiled.is_valid(value)) {
            message(output, error_len, "Value does not satisfy JSON Schema");
            return 1;
        }
        return 0;
    } catch (const std::exception& e) {
        message(output, error_len, e.what());
        return 2;
    } catch (...) {
        message(output, error_len, "JSON Schema validation failed");
        return 2;
    }
}
