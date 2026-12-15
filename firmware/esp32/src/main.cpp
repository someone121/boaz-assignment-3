// Board entry point for the dispatch firmware (feature 006).
// T001: a boot log only. Later tasks wire the network, session and console here;
// every decision they make lives in the host-tested libraries under lib/.
#include <Arduino.h>

#include "fp_guard.h"

void setup() {
    Serial.begin(115200);
    Serial.println("[dispatch] boot");
    // T003: doubles must behave as in Python. T020 halts the board when this fails.
    Serial.println(elevator::fp_self_test() ? "[dispatch] fp self-test ok"
                                            : "[dispatch] fp self-test FAILED");
}

void loop() {
    delay(1000);
}
