# Ultrasound Probe Manipulator

## Board Instructions

To upload firmware to the ESP32:

1. Navigate to the `UltrasoundProbeController` folder.
2. Open the `main.cpp` file located inside the `src` directory using the Arduino IDE.
3. Install the necessary libraries (e.g., `AccelStepper`).
4. Compile and upload the firmware to the connected ESP32 board.

**Stepper Calibration:**

Both threaded stepper rods should calibrate at the beginning of each microcontroller boot. Each motor will move left or right until its respective carrier reaches the appropriate limit switch.

---

## Computer-Side Instructions

To run the computer-side application:

1. Navigate to the `UltrasoundProbeAPP` folder.
2. Activate the provided Python virtual environment using the following Bash command:

   ```bash
   source appEnv/bin/activate
   ```

   If successful, the terminal prompt should change to indicate that the environment is active.

3. Execute the application using:

   ```bash
   python3 -m src.app
   ```

   Depending on your Python version and environment configuration, you may need to use a different Python executable.

---

## Data Protocol

**Last Updated: December 18, 2026**

Several commands are available for communicating probe position, angle, and speed between the computer and the ESP32. These commands are divided into three categories, outlined below.

*Command annotations are enclosed within `<...>` brackets.*

### 1. Position Commands

**Command Format:**

```text
POS:<position digits (mm)><angle magnitude digits><angle sign>
```

The `POS:` command sets the probe to an absolute position and angle on the linear actuator. All subsequent speed commands will operate relative to this position.

**Parameters:**

- `position digits`: Absolute linear position in millimeters (positive).
- `angle magnitude digits`: Absolute angular position in degrees.
- `angle sign`: `1` for positive (counterclockwise), `0` for negative (clockwise).

**Example:**

```text
POS:45051
```

This command moves the probe to a linear position of **45 mm** (approximately the center of the manipulator) and sets its angle to **5 degrees counterclockwise**.

### 2. Speed Commands

Speed commands are transmitted continuously by the computer to adjust the probe according to the application's waveform.

After receiving the `BEGIN` signal (described below), the microcontroller begins reading serial speed commands as quickly as possible (approximately every 10 ms).

**Command Format:**

```text
<speed sign><speed magnitude><angle sign><angle magnitude>
```

**Parameters:**

- `speed sign`: `1` for positive, `0` for negative.
- `speed magnitude`: Speed value in the specified units (mm).
- `angle sign`: `1` for counterclockwise, `0` for clockwise.
- `angle magnitude`: Absolute angle adjustment in degrees.

**Example:**

```text
0101100
```

Broken down for clarity:

```text
010 1 10 0
```

This command moves the probe in the positive direction at a speed of **10 units (mm)** and adjusts the probe to an absolute angle of **10 degrees counterclockwise**.

### 3. Custom Signals

#### `BEGIN`

After a `POS:` command has been received and the probe has adjusted to its new absolute position, the microcontroller must know when to begin interpreting incoming speed commands.

This synchronization is necessary to ensure that the waveform begins at the correct point relative to the previously established probe position, keeping the probe centered around the absolute position set earlier.

The `BEGIN` signal is therefore transmitted every time the waveform's speed data repeats, signaling the microcontroller to begin interpreting the next sequence of speed commands.


## CAD Link

Holistic OnShape CAD files are available [here](https://cad.onshape.com/documents/d1b5b852fc82e4a23eea9fa3/w/6fbc8e421eb8a06c48a15b27/e/098394760af10bacaacebcf4?renderMode=0&uiState=6b34b3497ecd6b11e928f05a). Please note that you may need to create an OnShape account to view these files.
