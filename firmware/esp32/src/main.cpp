// Board entry point for the dispatch firmware (feature 006).
// T001: a boot log only. Later tasks wire the network, session and console here;
// every decision they make lives in the host-tested libraries under lib/.
#include <Arduino.h>

void setup() {
    Serial.begin(115200);
    Serial.println("[dispatch] boot");
}

void loop() {
    delay(1000);
}
