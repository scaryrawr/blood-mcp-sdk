// Include the shipped reader so the tests exercise the exact fast-path code,
// including duplicate handling before its normalizing DOM is acted upon.
#include "../native/io.cpp"
#include <cassert>
#include <iostream>

int main() {
    std::vector<std::pair<std::string, bool>> cases;
    auto params = [&](const std::string& value, bool cancel) {
        cases.emplace_back("{\"jsonrpc\":\"2.0\",\"method\":\"notifications/cancelled\",\"params\":" + value + "}", cancel);
    };
    params(R"({"requestId":1})", true);
    params(R"({"requestId":1,"reason":"done"})", true);
    params(R"({"requestId":1,"_meta":{"example.test/key":null,"":true}})", true);
    params(R"({"requestId":1,"future":{"value":[null,0.5]}})", true);
    for (const auto& value : {"null", "false", "42", "[]", "{}"}) params(value, false);
    for (const auto& value : {
        R"({"requestId":1,"reason":null})", R"({"requestId":1,"reason":false})",
        R"({"requestId":1,"_meta":null})", R"({"requestId":1,"_meta":{"bad key":true}})",
        R"({"requestId":1,"_meta":{"1bad.test/key":true}})", R"({"requestId":1,"_meta":{"bad./key":true}})",
        R"({"requestId":1,"_meta":{"test/name/other":true}})", R"({"requestId":1,"_meta":{"_bad":true}})",
        R"({"requestId":1,"_meta":{"io.modelcontextprotocol/subscriptionId":null}})",
        R"({"requestId":1,"requestId":1})", R"({"requestId":1,"request\u0049d":1})",
        R"({"requestId":1,"future":{"x":1,"x":2}})", R"({"requestId":null})",
        R"({"requestId":true})", R"({"requestId":"1"})"
    }) params(value, false);
    cases.emplace_back(R"({"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":1},"id":9})", false);
    cases.emplace_back(R"({"jsonrpc":"2.0","method":"other","method":"notifications/cancelled","params":{"requestId":1}})", false);
    cases.emplace_back(R"({"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":1}} trailing)", false);
    std::string nested = "null";
    for (size_t i = 0; i < 80; ++i) nested = "[" + nested + "]";
    params("{\"requestId\":1,\"future\":" + nested + "}", false);
    std::string large = "[null";
    for (size_t i = 0; i < 32773; ++i) large += ",null";
    params("{\"requestId\":1,\"future\":" + large + "]}", false);
    // Match Blood's params-rooted inclusive depth-64 / 32768-node limits.
    for (size_t depth : {size_t(63), size_t(64)}) {
        std::string value = "null";
        for (size_t i = 0; i < depth; ++i) value = "[" + value + "]";
        params("{\"requestId\":1,\"future\":" + value + "}", depth == 63);
    }
    for (size_t count : {size_t(32765), size_t(32766)}) {
        std::string value = "[null";
        for (size_t i = 1; i < count; ++i) value += ",null";
        params("{\"requestId\":1,\"future\":" + value + "]}", count == 32765);
    }
    for (size_t i = 0; i < cases.size(); ++i) {
        io_state state(1048576);
        state.active.emplace("1", false);
        enqueue(&state, cases[i].first);
        if (state.active.at("1") != cases[i].second) {
            std::cerr << "Cancellation case " << i << " failed\n";
            return 1;
        }
        assert(!state.failed && state.lines.size() == 1);
    }
    std::cout << "Native cancellation safety passed: " << cases.size()
              << " shape/metadata/duplicate/bounds/identity checks\n";
}
