// T018 and T022: the board's decisions about its client, its network and its stored settings
// (feature 006, research R7 and R8, contracts/device-server.md "Listening").
#include <unity.h>

#include <cmath>
#include <cstring>
#include <string>
#include <vector>

#include "client_slot.h"
#include "net_config.h"
#include "settings_codec.h"

using namespace elevator;

static std::vector<std::string> logs;
static void log_line(const char* text) { logs.push_back(text); }

void setUp() { logs.clear(); }
void tearDown() {}

// ------------------------------------------------------------------------------- ClientSlot

static void test_first_client_is_accepted() {
    ClientSlot slot(log_line);
    TEST_ASSERT_FALSE(slot.active());
    TEST_ASSERT_FALSE(slot.take_reset());
    TEST_ASSERT_FALSE(slot.accept("192.168.4.2"));  // nobody to stop
    TEST_ASSERT_TRUE(slot.active());
    TEST_ASSERT_TRUE(slot.take_reset());
    TEST_ASSERT_FALSE(slot.take_reset());  // once
    TEST_ASSERT_EQUAL_STRING("client connected 192.168.4.2", logs.at(0).c_str());
}

static void test_new_client_replaces_the_old_one() {
    ClientSlot slot(log_line);
    slot.accept("192.168.4.2");
    slot.take_reset();
    TEST_ASSERT_TRUE(slot.accept("192.168.4.3"));  // stop the old one
    TEST_ASSERT_TRUE(slot.active());
    TEST_ASSERT_TRUE(slot.take_reset());
    TEST_ASSERT_EQUAL_STRING("client replaced 192.168.4.2 by 192.168.4.3", logs.at(1).c_str());
}

static void test_disconnect_empties_the_slot() {
    ClientSlot slot(log_line);
    slot.close();  // nobody there: nothing happens
    TEST_ASSERT_FALSE(slot.take_reset());
    TEST_ASSERT_EQUAL_INT(0, static_cast<int>(logs.size()));
    slot.accept("192.168.4.2");
    slot.take_reset();
    slot.close();
    TEST_ASSERT_FALSE(slot.active());
    TEST_ASSERT_TRUE(slot.take_reset());
    TEST_ASSERT_EQUAL_STRING("client closed", logs.at(1).c_str());
    TEST_ASSERT_FALSE(slot.accept("192.168.4.4"));
    TEST_ASSERT_EQUAL_STRING("client connected 192.168.4.4", logs.at(2).c_str());
}

// --------------------------------------------------------------------------------- network

static void test_access_point_settings() {
    const char* warning = nullptr;
    ApSettings ap = choose_access_point("my-board", "long-enough", &warning);
    TEST_ASSERT_EQUAL_STRING("my-board", ap.ssid);
    TEST_ASSERT_EQUAL_STRING("long-enough", ap.password);
    TEST_ASSERT_NULL(warning);
    ap = choose_access_point("my-board", "12345678", &warning);
    TEST_ASSERT_EQUAL_STRING("12345678", ap.password);
    TEST_ASSERT_NULL(warning);
}

static void test_bad_password_falls_back_to_the_placeholder() {
    const std::string too_long(64, 'p');
    for (const char* password : {static_cast<const char*>(nullptr), "", "1234567", too_long.c_str()}) {
        const char* warning = nullptr;
        const ApSettings ap = choose_access_point("my-board", password, &warning);
        TEST_ASSERT_EQUAL_STRING("my-board", ap.ssid);
        TEST_ASSERT_EQUAL_STRING("change-me-please", ap.password);
        TEST_ASSERT_NOT_NULL(warning);
    }
    const char* warning = nullptr;
    TEST_ASSERT_EQUAL_STRING("elevator-dispatch", choose_access_point(nullptr, nullptr, &warning).ssid);
    TEST_ASSERT_EQUAL_STRING("elevator-dispatch", choose_access_point("", "long-enough", &warning).ssid);
}

static void test_access_point_is_the_default() {
    for (const char* ssid : {static_cast<const char*>(nullptr), ""}) {
        NetPlan plan(ssid);
        TEST_ASSERT_TRUE(plan.begin(0) == NetAction::StartAccessPoint);
        TEST_ASSERT_TRUE(plan.mode() == NetMode::AccessPoint);
        TEST_ASSERT_TRUE(plan.update(false, 60000) == NetAction::None);
    }
}

static void test_station_joins() {
    NetPlan plan("home");
    TEST_ASSERT_TRUE(plan.begin(1000) == NetAction::JoinNetwork);
    TEST_ASSERT_TRUE(plan.mode() == NetMode::Joining);
    TEST_ASSERT_TRUE(plan.update(false, 5000) == NetAction::None);
    TEST_ASSERT_TRUE(plan.update(true, 6000) == NetAction::None);
    TEST_ASSERT_TRUE(plan.mode() == NetMode::Station);
    TEST_ASSERT_TRUE(plan.update(true, 600000) == NetAction::None);
}

static void test_station_timeout_falls_back_to_the_access_point() {
    NetPlan plan("home");
    plan.begin(1000);
    TEST_ASSERT_TRUE(plan.update(false, 5999) == NetAction::None);
    TEST_ASSERT_TRUE(plan.update(false, 6000) == NetAction::JoinNetwork);  // try again
    TEST_ASSERT_TRUE(plan.update(false, 6001) == NetAction::None);
    TEST_ASSERT_TRUE(plan.update(false, 11000) == NetAction::JoinNetwork);
    TEST_ASSERT_TRUE(plan.mode() == NetMode::Joining);
    TEST_ASSERT_TRUE(plan.update(false, 15999) == NetAction::None);  // a retry does not extend the 15 s
    TEST_ASSERT_TRUE(plan.update(false, 16000) == NetAction::StartAccessPoint);
    TEST_ASSERT_TRUE(plan.mode() == NetMode::AccessPoint);
    TEST_ASSERT_TRUE(plan.update(false, 90000) == NetAction::None);
}

static void test_station_drop_rejoins_without_a_reboot() {
    NetPlan plan("home");
    plan.begin(0);
    plan.update(true, 2000);
    TEST_ASSERT_TRUE(plan.update(false, 100000) == NetAction::JoinNetwork);
    TEST_ASSERT_TRUE(plan.mode() == NetMode::Joining);
    TEST_ASSERT_TRUE(plan.update(false, 105000) == NetAction::JoinNetwork);
    TEST_ASSERT_TRUE(plan.update(false, 110000) == NetAction::JoinNetwork);
    TEST_ASSERT_TRUE(plan.update(false, 114999) == NetAction::None);  // a fresh 15 s
    TEST_ASSERT_TRUE(plan.update(true, 114999) == NetAction::None);
    TEST_ASSERT_TRUE(plan.mode() == NetMode::Station);
    TEST_ASSERT_TRUE(plan.update(false, 200000) == NetAction::JoinNetwork);
    TEST_ASSERT_TRUE(plan.update(false, 215000) == NetAction::StartAccessPoint);
}

static void test_clock_wrap_does_not_end_the_wait() {
    NetPlan plan("home");
    plan.begin(0xFFFFF000u);  // millis() wraps after 49 days
    TEST_ASSERT_TRUE(plan.update(false, 500) == NetAction::None);
    TEST_ASSERT_TRUE(plan.update(false, 5000) == NetAction::JoinNetwork);
    TEST_ASSERT_TRUE(plan.update(false, 20000) == NetAction::StartAccessPoint);
}

// -------------------------------------------------------------------------- stored settings

static void expect_settings(const Settings& settings, Algorithm algorithm, double alpha) {
    TEST_ASSERT_TRUE(settings.algorithm == algorithm);
    TEST_ASSERT_TRUE(settings.alpha == alpha);
    TEST_ASSERT_FALSE(settings.pending);
}

static void test_settings_round_trip() {
    for (Algorithm algorithm : {Algorithm::Fcfs, Algorithm::Scan, Algorithm::CostInsertion}) {
        Settings settings;
        settings.stage_algorithm(algorithm);
        settings.stage_alpha(0.1);
        const StoredSettings stored = encode_settings(settings);
        bool valid = false;
        expect_settings(decode_settings(stored, &valid), algorithm, 0.1);
        TEST_ASSERT_TRUE(valid);
    }
}

static void test_first_flash_gives_the_defaults() {
    bool valid = false;
    expect_settings(decode_settings(StoredSettings(), &valid), Algorithm::CostInsertion, 1.0);
    TEST_ASSERT_TRUE(valid);
}

static void test_corrupt_values_give_the_defaults() {
    StoredSettings bad_name;
    bad_name.algo = "lifo";
    bad_name.has_alpha = true;
    bad_name.alpha = 0.5;
    for (int i = 0; i < 5; ++i) {
        StoredSettings stored;
        stored.algo = "scan";
        stored.has_alpha = true;
        const double alphas[] = {-1.0, std::nan(""), HUGE_VAL, -HUGE_VAL};
        if (i == 4) {
            stored = bad_name;
        } else {
            stored.alpha = alphas[i];
        }
        bool valid = true;
        expect_settings(decode_settings(stored, &valid), Algorithm::CostInsertion, 1.0);
        TEST_ASSERT_FALSE(valid);
    }
}

int main(int, char**) {
    UNITY_BEGIN();
    RUN_TEST(test_first_client_is_accepted);
    RUN_TEST(test_new_client_replaces_the_old_one);
    RUN_TEST(test_disconnect_empties_the_slot);
    RUN_TEST(test_access_point_settings);
    RUN_TEST(test_bad_password_falls_back_to_the_placeholder);
    RUN_TEST(test_access_point_is_the_default);
    RUN_TEST(test_station_joins);
    RUN_TEST(test_station_timeout_falls_back_to_the_access_point);
    RUN_TEST(test_station_drop_rejoins_without_a_reboot);
    RUN_TEST(test_clock_wrap_does_not_end_the_wait);
    RUN_TEST(test_settings_round_trip);
    RUN_TEST(test_first_flash_gives_the_defaults);
    RUN_TEST(test_corrupt_values_give_the_defaults);
    return UNITY_END();
}
