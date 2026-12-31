#include <Arduino.h>
#include <AccelStepper.h>

#define testStepperSTEP 26
#define testStepperDIR  25

AccelStepper accel1(
    AccelStepper::DRIVER,
    testStepperSTEP,
    testStepperDIR
);

bool goingToEnd = true;

void setup() {
    Serial.begin(115200);

    accel1.setMaxSpeed(4000);
    accel1.setAcceleration(4000);

    accel1.moveTo(12000);
}

void loop() {
    if (accel1.distanceToGo() == 0) {
        goingToEnd = !goingToEnd;

        if (goingToEnd) {
            Serial.println("Moving to 12000");
            accel1.moveTo(12000);
        } else {
            Serial.println("Moving to 0");
            accel1.moveTo(0);
        }
    }

    accel1.run();
}