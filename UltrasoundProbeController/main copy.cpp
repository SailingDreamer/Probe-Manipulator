#include <Arduino.h>
#include <AccelStepper.h>

#define rightRearBankLimit 15
#define leftRearBankLimit 2
#define rightFrontBankLimit 0
#define leftFrontBankLimit 4

float axleDifferenceMM = 50;
float limitMM = 90;

bool recalibrationDirection = true;
bool recalibrationDirectionLocked = true;

// #define rightBankStepperDIR 26
// #define leftBankStepperDIR 14
// #define rightBankStepperSTEP 27
// #define leftBankStepperSTEP 12

#define leftBankStepperDIR 25
#define rightBankStepperDIR 32
#define leftBankStepperSTEP 26
#define rightBankStepperSTEP 33

#define STEPS_PER_REVOLUTION 1627

#define REGULAR_STEPPER_ACCELERATION 5000

// #define STEPS_PER_REVOLUTION 4096*16

volatile bool rearRightLimitActivated = false;
volatile bool rearLeftLimitActivated = false;
volatile bool frontRightLimitActivated = false;
volatile bool frontLeftLimitActivated = false;

bool isRecalibrating = true;

#define distanceWithinLimitMM 1000

float traversalRatioPerRevMM = 8;
int STEPPER_SPEED = 6000; //4000
int STEPPER_ACCELERATION = 5000; //4000

void IRAM_ATTR rightRearATTR() {
  rearRightLimitActivated = true;
  isRecalibrating = true;

  if (!recalibrationDirectionLocked) {
    recalibrationDirection = false;
  }
}

void IRAM_ATTR leftRearATTR() {
  rearLeftLimitActivated = true;
  isRecalibrating = true;

  if (!recalibrationDirectionLocked) {
    recalibrationDirection = false;
  }
}

void IRAM_ATTR rightFrontATTR() {
  frontRightLimitActivated = true;
  isRecalibrating = true;

  if (!recalibrationDirectionLocked) {
    recalibrationDirection = true;
  }
}

void IRAM_ATTR leftFrontATTR() {
  frontLeftLimitActivated = true;
  isRecalibrating = true;

  if (!recalibrationDirectionLocked) {
    recalibrationDirection = true;
  }
}

AccelStepper rightBankStepper(
  AccelStepper::DRIVER,
  rightBankStepperSTEP,
  rightBankStepperDIR
);

// #define testStepperSTEP 26
// #define testStepperDIR  25

// AccelStepper rightBankStepper(
//     AccelStepper::DRIVER,
//     testStepperSTEP,
//     testStepperDIR
// );

AccelStepper leftBankStepper(
  AccelStepper::DRIVER,
  leftBankStepperSTEP,
  leftBankStepperDIR
);

void setup() {
  Serial.begin(115200);

  pinMode(rightRearBankLimit, INPUT_PULLUP);
  pinMode(leftRearBankLimit, INPUT_PULLUP);
  pinMode(rightFrontBankLimit, INPUT_PULLUP);
  pinMode(leftFrontBankLimit, INPUT_PULLUP);

  attachInterrupt(
    digitalPinToInterrupt(rightRearBankLimit),
    rightRearATTR,
    FALLING
  );

  attachInterrupt(
    digitalPinToInterrupt(leftRearBankLimit),
    leftRearATTR,
    FALLING
  );

  attachInterrupt(
    digitalPinToInterrupt(rightFrontBankLimit),
    rightFrontATTR,
    FALLING
  );

  attachInterrupt(
    digitalPinToInterrupt(leftFrontBankLimit),
    leftFrontATTR,
    FALLING
  );

  rightBankStepper.setAcceleration(STEPPER_ACCELERATION);
  rightBankStepper.setMaxSpeed(STEPPER_SPEED);
  rightBankStepper.setCurrentPosition(0);
  rightBankStepper.setPinsInverted(true, false, false);

  leftBankStepper.setAcceleration(STEPPER_ACCELERATION);
  leftBankStepper.setMaxSpeed(STEPPER_SPEED);
  leftBankStepper.setCurrentPosition(0);
  leftBankStepper.setPinsInverted(true, false, false);
}

void traverseRightBankToABS(int distanceMM) {
  if (distanceMM > limitMM || distanceMM < 0) {
    Serial.println("Traversal limit " + String(distanceMM) + " is out of range.");
    return;
  }

  rightBankStepper.moveTo(
    (long)(STEPS_PER_REVOLUTION * (distanceMM / traversalRatioPerRevMM))
  );
}

void traverseLeftBankToABS(int distanceMM) {
  if (distanceMM > limitMM || distanceMM < 0) {
    Serial.println("Traversal limit " + String(distanceMM) + " is out of range.");
    return;
  }

  leftBankStepper.moveTo(
    (long)(STEPS_PER_REVOLUTION * (distanceMM / traversalRatioPerRevMM))
  );
}

void traverseRightBankToREL(int distanceMM) {
  rightBankStepper.move(
    (long)(STEPS_PER_REVOLUTION * (distanceMM / traversalRatioPerRevMM))
  );
}

void traverseLeftBankToREL(int distanceMM) {
  leftBankStepper.move(
    (long)(STEPS_PER_REVOLUTION * (distanceMM / traversalRatioPerRevMM))
  );
}

void traverseRightBankSpeed(int MMPerSec) {
  // Serial.println(STEPS_PER_REVOLUTION * (MMPerSec / traversalRatioPerRevMM));
  rightBankStepper.setSpeed(
    (long) (STEPS_PER_REVOLUTION * (MMPerSec / traversalRatioPerRevMM))
  );
}

void traverseLeftBankSpeed(int MMPerSec) {
  // Serial.println((MMPerSec / traversalRatioPerRevMM));
  leftBankStepper.setSpeed(
    (long) (STEPS_PER_REVOLUTION * (MMPerSec / traversalRatioPerRevMM))
  );
}

bool areBanksStationary() {
  return !leftBankStepper.isRunning() &&
         !rightBankStepper.isRunning();
}

void resetSwitchConditions() {
  rearRightLimitActivated = false;
  rearLeftLimitActivated = false;
  frontRightLimitActivated = false;
  frontLeftLimitActivated = false;
}

bool initialSwitchRange = false;

void recalibrate() {
  recalibrationDirectionLocked = true;
  // Serial.println("recalibrating...");

  rightBankStepper.setAcceleration(25000);
  leftBankStepper.setAcceleration(25000);

  if (recalibrationDirection) {
    if (rearRightLimitActivated) {
      traverseRightBankSpeed(0);
      rightBankStepper.stop();
    } else {
      // traverseRightBankSpeed(-50);
      // rightBankStepper.setSpeed(-1627*6);
      // rightBankStepper.moveTo(-4000);
      traverseRightBankToREL(-12);
    }

    if (rearLeftLimitActivated) {
      traverseLeftBankSpeed(0);
      leftBankStepper.stop();
    } else {
      // traverseLeftBankSpeed(-50);
      // leftBankStepper.setSpeed(-1627*6);
      // leftBankStepper.moveTo(-4000);
      traverseLeftBankToREL(-12);
    }

    if (rearLeftLimitActivated && rearRightLimitActivated) {
      rightBankStepper.setCurrentPosition(0);
      leftBankStepper.setCurrentPosition(0);

      initialSwitchRange = true;
      Serial.println("finished recalibration rear");

      rightBankStepper.setAcceleration(REGULAR_STEPPER_ACCELERATION);
      leftBankStepper.setAcceleration(REGULAR_STEPPER_ACCELERATION);

      resetSwitchConditions();
    }


  } else {
    if (frontRightLimitActivated) {
      traverseRightBankSpeed(0);
      rightBankStepper.stop();
    } else {
      // traverseRightBankSpeed(-50);
      // rightBankStepper.setSpeed(-1627*6);
      // rightBankStepper.moveTo(-4000);
      traverseRightBankToREL(12);
    }

    if (frontLeftLimitActivated) {
      traverseLeftBankSpeed(0);
      leftBankStepper.stop();
    } else {
      // traverseLeftBankSpeed(-50);
      // leftBankStepper.setSpeed(-1627*6);
      // leftBankStepper.moveTo(-4000);
      traverseLeftBankToREL(12);
    }



    if (frontRightLimitActivated && frontLeftLimitActivated) {
      int ending = (long)(STEPS_PER_REVOLUTION * (limitMM / traversalRatioPerRevMM));

      rightBankStepper.setCurrentPosition(ending);
      leftBankStepper.setCurrentPosition(ending);

      initialSwitchRange = true;
      Serial.println("finished recalibration front");

      rightBankStepper.setAcceleration(REGULAR_STEPPER_ACCELERATION);
      leftBankStepper.setAcceleration(REGULAR_STEPPER_ACCELERATION);

      resetSwitchConditions();
    }
  }

  // if (rearLeftLimitActivated && rearRightLimitActivated) {
  //   rightBankStepper.setCurrentPosition(0);
  //   leftBankStepper.setCurrentPosition(0);

  //   initialSwitchRange = true;
  //   Serial.println("finished recalibration rear");

  //   resetSwitchConditions();
  // } else if (frontRightLimitActivated && frontLeftLimitActivated){
  //   rightBankStepper.setCurrentPosition(90);
  //   leftBankStepper.setCurrentPosition(90);

  //   initialSwitchRange = true;
  //   Serial.println("finished recalibration front");

  //   resetSwitchConditions();
  // }
}

//clockwise is positive and the lower 
void moveToABSPositionAndAngle(float positionMM, float angle) {
  traverseRightBankToABS(positionMM);

  int sign = int(angle/abs(angle));
  Serial.println(sign);

  if (angle == 0.0f) {
    traverseLeftBankToABS(positionMM);
  } else {
    traverseLeftBankToABS(positionMM + 1/tan((90-abs(angle)) * (PI/180)) * axleDifferenceMM * sign);
  }
}

int currentState = 0;
bool firstClear = true;

void loop() {
  // Safety limits and initial recalibration procedures

  // if (rearRightLimitActivated ||
  //     rearLeftLimitActivated ||
  //     frontRightLimitActivated ||
  //     frontLeftLimitActivated) {

  //   isRecalibrating = true;

  //   resetSwitchConditions()
  // }

  //Precursorary conditional to move the machine off the limit switches before commiting to the actual program.
  if (initialSwitchRange) {
    if (recalibrationDirection) {
      traverseRightBankToABS(10);
      traverseLeftBankToABS(10);
    } else {
      traverseRightBankToABS(limitMM-10);
      traverseLeftBankToABS(limitMM-10);
    }

    if(areBanksStationary()) {
      initialSwitchRange = false;
      isRecalibrating = false;
      resetSwitchConditions();
      recalibrationDirectionLocked = false;

      //if the other 
      if (recalibrationDirection) {
        recalibrationDirection = false;
      } else {
        recalibrationDirection = true;
        isRecalibrating = true;
      }
    }

  } else if (isRecalibrating) {
    //used to reset the switch states in order for both linear actuators to move back.
    // Serial.println(isRecalibrating);
    if (firstClear) {
      resetSwitchConditions();
      firstClear = false;
    }
  // if (false) {

    recalibrate();

    // Updating function for specific speed adjustments
    // used in recalibrate().
    // rightBankStepper.runSpeed();
    // leftBankStepper.runSpeed();

  } else {
    firstClear = true;
    // Serial.println("back and forth");

    // Move from one absolute position to another,
    // relative to the rear limit switch used during calibration.

    if (areBanksStationary()) {
      // reset = !reset;
      // if (reset) {
      //   // Serial.println("here");
      //   // rightBankStepper.moveTo(0);
      //   traverseRightBankToABS(90);
      //   traverseLeftBankToABS(5);
      //   // rightBankStepper.moveTo(1627*8);
      // } else {
      //   traverseRightBankToABS(5);
      //   traverseLeftBankToABS(90);
      // }

      // Serial.println(0.33*limitMM);

      // traverseRightBankToABS(50);
      // traverseLeftBankToABS(50);

      // moveToABSPositionAndAngle((1/3)*limitMM, 0);




      switch (currentState%3) {
        case 0:
          // moveToABSPositionAndAngle(0.33*limitMM, -25);
          moveToABSPositionAndAngle(0.15*limitMM, 5);
          // moveToABSPositionAndAngle(0.9*limitMM, -40);
          Serial.println((1/3)*limitMM);
          Serial.println("1");
          break;
        case 1:
          moveToABSPositionAndAngle(0.5*limitMM, 0);
          Serial.println("1");
          break;
        case 2:
          // moveToABSPositionAndAngle(0.66*limitMM, 25);
          moveToABSPositionAndAngle(0.85*limitMM, -5);
          // moveToABSPositionAndAngle(0.1*limitMM, 40);
          Serial.println("here");
          break;
        default:
          break;


          
      }

      currentState++;
    }

    // moveToABSPositionAndAngle(, float angle);
  }

  rightBankStepper.run();
  leftBankStepper.run();
}
