// Test-only adapter around the exact C ABI used by Blood. One JSON input/output per line.
#include <jsoncons/json.hpp>
#include <cstdint>
#include <iostream>
#include <string>

extern "C" int32_t blood_mcp_schema(const uint8_t*, size_t, const uint8_t*, size_t,
                                   uint8_t*, size_t, int32_t) noexcept;

int main() {
    std::string line;
    while (std::getline(std::cin, line)) {
        try {
            auto input = jsoncons::json::parse(line);
            auto schema = input.at("schema").to_string();
            auto instance = input.at("instance").to_string();
            uint8_t error[1024]{};
            auto status = blood_mcp_schema(reinterpret_cast<const uint8_t*>(schema.data()), schema.size(),
                reinterpret_cast<const uint8_t*>(instance.data()), instance.size(), error, sizeof(error),
                input.get_value_or<int>("mode", 1));
            jsoncons::json result;
            result["status"] = status;
            result["error"] = reinterpret_cast<const char*>(error);
            std::cout << result << std::endl;
        } catch (const std::exception& e) {
            jsoncons::json result;
            result["driverError"] = e.what();
            std::cout << result << std::endl;
        }
    }
}
