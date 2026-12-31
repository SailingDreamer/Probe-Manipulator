
import sys
from pathlib import Path

import numpy as np
import serial
from serial.tools import list_ports

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFileDialog,
    QMessageBox, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QComboBox, QSpinBox, QDoubleSpinBox,
    QGroupBox, QFormLayout, QStatusBar, QPlainTextEdit,
    QSlider, QSizePolicy, QScrollArea
)

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure


# ==================================================
# DIRECTORY CONFIGURATION
# ==================================================

PROGRAM_DIR = Path(__file__).resolve().parent

# The pulses directory is expected one directory
# above the folder containing this Python file.

PULSES_DIR = PROGRAM_DIR.parent / "pulses"

# Fallback if pulses is instead alongside this file.
if not PULSES_DIR.exists():
    if (PROGRAM_DIR / "pulses").exists():
        PULSES_DIR = PROGRAM_DIR / "pulses"

def add_zeros_to_front(input, length):
    if (len(input) > length):
        raise ValueError("Length cannot be shorter than input")
    return "0"*(length - len(input)) + input


# ==================================================
# WAVEFORM GRAPH
# ==================================================

class WaveformCanvas(FigureCanvasQTAgg):

    def __init__(self, parent=None):

        self.figure = Figure(
            figsize=(8, 7),
            tight_layout=True
        )

        self.axes = self.figure.add_subplot(111)

        super().__init__(self.figure)
        self.setParent(parent)

    def plot_waveform(self, values, amplitude):

        self.axes.clear()

        self.axes.set_title("Waveform Preview")
        self.axes.set_xlabel("Sample")
        self.axes.set_ylabel("Speed")

        self.axes.grid(True, alpha=0.3)

        if values is not None and len(values):

            # Values are already normalized to [-1, 1].
            scaled = np.clip(values, -1.0, 1.0) * amplitude

            self.axes.plot(
                scaled,
                linewidth=1.2
            )

            self.axes.axhline(
                0,
                linewidth=0.8
            )

            limit = max(amplitude * 1.1, 1)

            self.axes.set_ylim(
                -limit,
                limit
            )

        self.draw()


# ==================================================
# MAIN APPLICATION
# ==================================================

class WaveformStreamer(QMainWindow):

    def __init__(self):

        super().__init__()

        self.setWindowTitle(
            "NPZ Waveform USB Streamer"
        )

        self.resize(1100, 1200)

        self.npz_data = None
        self.waveform = None
        self.playback_waveform = None

        self.serial_port = None

        self.sample_index = 0
        self.playing = False

        self.serial_rx_buffer = b""

        # ------------------------------------------
        # WAVEFORM OUTPUT TIMER
        # ------------------------------------------

        self.timer = QTimer(self)

        self.timer.setTimerType(
            Qt.TimerType.PreciseTimer
        )

        self.timer.setInterval(20)

        self.timer.timeout.connect(
            self.send_next_sample
        )

        # ------------------------------------------
        # SERIAL RESPONSE TIMER
        # ------------------------------------------

        self.serial_timer = QTimer(self)

        self.serial_timer.setInterval(20)

        self.serial_timer.timeout.connect(
            self.read_serial
        )

        self._build_ui()
        self.refresh_ports()

    # ==================================================
    # USER INTERFACE
    # ==================================================

    def _build_ui(self):

        central = QWidget()
        root = QVBoxLayout(central)

        # ------------------------------------------
        # NPZ FILE CONTROLS
        # ------------------------------------------

        file_group = QGroupBox("Waveform File")

        file_layout = QHBoxLayout(file_group)

        self.file_label = QLabel(
            "No NPZ file loaded"
        )

        self.load_button = QPushButton(
            "Load NPZ"
        )

        self.load_button.clicked.connect(
            self.load_npz
        )

        self.array_combo = QComboBox()

        self.array_combo.currentTextChanged.connect(
            self.select_array
        )

        file_layout.addWidget(self.load_button)
        file_layout.addWidget(QLabel("Array:"))
        file_layout.addWidget(self.array_combo)
        file_layout.addWidget(self.file_label, 1)

        root.addWidget(file_group)

        # ------------------------------------------
        # WAVEFORM GRAPH
        # ------------------------------------------

        self.canvas = WaveformCanvas(self)
        self.canvas.setMinimumHeight(450)
        self.canvas.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding
        )

        root.addWidget(
            self.canvas,
            3
        )

        # ------------------------------------------
        # WAVEFORM SETTINGS
        # ------------------------------------------

        controls_group = QGroupBox(
            "Waveform Controls"
        )

        controls_layout = QFormLayout(
            controls_group
        )

        self.amplitude_spin = QSpinBox()

        self.amplitude_spin.setRange(
            0,
            100000
        )

        self.amplitude_spin.setValue(10)

        self.amplitude_spin.valueChanged.connect(
            self.update_plot
        )

        self.frequency_spin = QDoubleSpinBox()

        self.frequency_spin.setRange(
            0.1,
            10.0
        )

        self.frequency_spin.setSingleStep(0.1)
        self.frequency_spin.setDecimals(2)
        self.frequency_spin.setValue(0.2)
        self.frequency_spin.setSuffix(" Hz")

        self.frequency_spin.valueChanged.connect(
            self.update_frequency
        )

        controls_layout.addRow(
            "Amplitude (maximum speed):",
            self.amplitude_spin
        )

        controls_layout.addRow(
            "Frequency:",
            self.frequency_spin
        )

        root.addWidget(controls_group)

        # ------------------------------------------
        # SERIAL CONNECTION
        # ------------------------------------------

        serial_group = QGroupBox(
            "ESP32 USB Connection"
        )

        serial_layout = QHBoxLayout(serial_group)

        self.port_combo = QComboBox()

        self.refresh_button = QPushButton(
            "Refresh Ports"
        )

        self.refresh_button.clicked.connect(
            self.refresh_ports
        )

        self.baud_combo = QComboBox()

        self.baud_combo.addItems([
            "115200",
            "9600",
            "57600",
            "230400",
            "460800",
            "921600"
        ])

        self.connect_button = QPushButton(
            "Connect"
        )

        self.connect_button.clicked.connect(
            self.toggle_connection
        )

        serial_layout.addWidget(QLabel("Port:"))
        serial_layout.addWidget(self.port_combo, 1)
        serial_layout.addWidget(self.refresh_button)

        serial_layout.addWidget(QLabel("Baud:"))
        serial_layout.addWidget(self.baud_combo)

        serial_layout.addWidget(self.connect_button)

        root.addWidget(serial_group)

        # ==========================================
        # INDEPENDENT POSITION / ANGLE CONTROL
        # ==========================================

        slider_group = QGroupBox(
            "Position and Angle Control"
        )

        slider_layout = QVBoxLayout(slider_group)

        # ---------------- Position slider ----------------

        position_row = QHBoxLayout()
        position_row.addWidget(QLabel("Position (mm):"))

        self.slider = QSlider(
            Qt.Orientation.Horizontal
        )

        self.slider.setRange(0, 90)
        self.slider.setInvertedAppearance(True)
        self.slider.setValue(0)
        self.slider.setTickPosition(
            QSlider.TickPosition.TicksBelow
        )
        self.slider.setTickInterval(10)

        self.slider_value_label = QLabel("0 mm")
        self.slider_value_label.setMinimumWidth(65)

        # self.slider.valueChanged.connect(
        #     self.slider_changed
        # )

        self.slider.valueChanged.connect(
            self.slider_changed
        )

        self.slider.sliderReleased.connect(
            self.slider_changed
        )

        position_row.addWidget(self.slider, 1)
        position_row.addWidget(self.slider_value_label)
        slider_layout.addLayout(position_row)

        # ---------------- Angle slider ----------------

        angle_row = QHBoxLayout()
        angle_row.addWidget(QLabel("Angle (degrees):"))

        self.angle_slider = QSlider(
            Qt.Orientation.Horizontal
        )

        self.angle_slider.setRange(-30, 30)
        self.angle_slider.setValue(0)
        self.angle_slider.setTickPosition(
            QSlider.TickPosition.TicksBelow
        )
        self.angle_slider.setTickInterval(5)

        self.angle_value_label = QLabel("0°")
        self.angle_value_label.setMinimumWidth(65)

        # self.angle_slider.valueChanged.connect(
        #     self.slider_changed
        # )

        self.angle_slider.valueChanged.connect(
            self.slider_changed
        )

        self.angle_slider.sliderReleased.connect(
            self.slider_changed
        )

        angle_row.addWidget(self.angle_slider, 1)
        angle_row.addWidget(self.angle_value_label)
        slider_layout.addLayout(angle_row)

        slider_description = QLabel(
            "Both sliders send position and angle together over USB. "
            "This control is separate from the waveform protocol."
        )
        slider_layout.addWidget(slider_description)

        root.addWidget(slider_group)

        # ------------------------------------------
        # SERIAL RESPONSE MONITOR
        # ------------------------------------------

        response_group = QGroupBox(
            "ESP32 Serial Responses"
        )

        response_layout = QVBoxLayout(
            response_group
        )

        self.response_log = QPlainTextEdit()

        self.response_log.setReadOnly(True)

        self.response_log.setMaximumBlockCount(
            2000
        )

        self.response_log.setPlaceholderText(
            "Waiting for serial responses from ESP32..."
        )

        self.response_log.setMinimumHeight(140)

        response_buttons = QHBoxLayout()

        self.clear_log_button = QPushButton(
            "Clear Log"
        )

        self.clear_log_button.clicked.connect(
            self.response_log.clear
        )

        response_buttons.addStretch()

        response_buttons.addWidget(
            self.clear_log_button
        )

        response_layout.addWidget(
            self.response_log
        )

        response_layout.addLayout(
            response_buttons
        )

        root.addWidget(response_group)

        # ------------------------------------------
        # PLAYBACK CONTROLS
        # ------------------------------------------

        playback_layout = QHBoxLayout()

        self.play_button = QPushButton(
            "Start Streaming"
        )

        self.play_button.clicked.connect(
            self.start_streaming
        )

        self.pause_button = QPushButton(
            "Pause"
        )

        self.pause_button.clicked.connect(
            self.pause_streaming
        )

        self.stop_button = QPushButton(
            "Stop"
        )

        self.stop_button.clicked.connect(
            self.stop_streaming
        )

        self.pause_button.setEnabled(False)
        self.stop_button.setEnabled(False)

        playback_layout.addWidget(
            self.play_button
        )

        playback_layout.addWidget(
            self.pause_button
        )

        playback_layout.addWidget(
            self.stop_button
        )

        playback_layout.addStretch()

        self.progress_label = QLabel(
            "Sample: —"
        )

        playback_layout.addWidget(
            self.progress_label
        )

        root.addLayout(playback_layout)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        scroll_area.setWidget(central)

        self.setCentralWidget(scroll_area)

        self.setStatusBar(QStatusBar())

        self.statusBar().showMessage(
            "Load an NPZ file to begin."
        )

    # ==================================================
    # NPZ LOADING
    # ==================================================

    def load_npz(self):

        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open waveform NPZ",
            str(PULSES_DIR),
            "NumPy archives (*.npz)"
        )

        if not path:
            return

        try:

            with np.load(
                path,
                allow_pickle=False
            ) as archive:

                arrays = {}

                for key in archive.files:

                    try:

                        arr = np.asarray(
                            archive[key]
                        )

                        if (
                            arr.size
                            and np.issubdtype(
                                arr.dtype,
                                np.number
                            )
                        ):

                            arr = np.asarray(
                                arr,
                                dtype=np.float64
                            ).ravel()

                            arr = arr[
                                np.isfinite(arr)
                            ]

                            if arr.size:

                                # Normalize every imported
                                # waveform independently.

                                peak = np.max(
                                    np.abs(arr)
                                )

                                if peak > 0:

                                    arr = arr / peak

                                else:

                                    arr = np.zeros_like(
                                        arr
                                    )

                                # Enforce normalized range.

                                arr = np.clip(
                                    arr,
                                    -1.0,
                                    1.0
                                )

                                arrays[key] = arr

                    except (ValueError, TypeError):
                        continue

            if not arrays:

                raise ValueError(
                    "No usable numeric arrays found."
                )

            self.npz_data = arrays

            self.file_label.setText(
                Path(path).name
            )

            self.array_combo.blockSignals(True)

            self.array_combo.clear()

            self.array_combo.addItems(
                list(arrays.keys())
            )

            self.array_combo.blockSignals(False)

            self.array_combo.setCurrentIndex(0)

            self.select_array(
                self.array_combo.currentText()
            )

            self.statusBar().showMessage(
                "NPZ file loaded and normalized."
            )

        except Exception as exc:

            QMessageBox.critical(
                self,
                "NPZ Loading Error",
                str(exc)
            )

    def select_array(self, key):

        if (
            not self.npz_data
            or key not in self.npz_data
        ):
            return

        self.pause_streaming()

        self.waveform = self.npz_data[key]

        self.sample_index = 0

        self.rebuild_playback_waveform()

        self.update_plot()

        self.progress_label.setText(
            f"Samples: {len(self.waveform):,}"
        )

    # ==================================================
    # WAVEFORM PROCESSING
    # ==================================================

    def update_plot(self, *_):

        self.canvas.plot_waveform(
            self.waveform,
            self.amplitude_spin.value()
        )

    def rebuild_playback_waveform(self):

        if (
            self.waveform is None
            or len(self.waveform) == 0
        ):

            self.playback_waveform = None
            return

        frequency = self.frequency_spin.value()

        # 20 ms output interval = 50 samples/sec.
        #
        # Samples per cycle = 50 / frequency.

        samples_per_cycle = max(
            2,
            round(50.0 / frequency)
        )

        source_x = np.linspace(
            0.0,
            1.0,
            len(self.waveform),
            endpoint=False
        )

        target_x = np.linspace(
            0.0,
            1.0,
            samples_per_cycle,
            endpoint=False
        )

        self.playback_waveform = np.interp(
            target_x,
            source_x,
            self.waveform,
            period=1.0
        )

        # Ensure interpolation cannot exceed
        # the normalized amplitude range.

        self.playback_waveform = np.clip(
            self.playback_waveform,
            -1.0,
            1.0
        )

    def update_frequency(self, *_):

        self.rebuild_playback_waveform()

        self.sample_index = 0

    # ==================================================
    # SERIAL CONNECTION
    # ==================================================

    def refresh_ports(self):

        current = self.port_combo.currentData()

        self.port_combo.clear()

        ports = list(
            list_ports.comports()
        )

        for port in ports:

            label = (
                f"{port.device} — {port.description}"
            )

            self.port_combo.addItem(
                label,
                port.device
            )

        if current:

            idx = self.port_combo.findData(
                current
            )

            if idx >= 0:
                self.port_combo.setCurrentIndex(idx)

        if not ports:

            self.port_combo.addItem(
                "No serial ports found",
                None
            )

    def toggle_connection(self):

        if (
            self.serial_port
            and self.serial_port.is_open
        ):

            self.disconnect_serial()
            return

        port_name = self.port_combo.currentData()

        if not port_name:

            QMessageBox.warning(
                self,
                "No Port",
                "Select an available serial port."
            )

            return

        try:

            baud = int(
                self.baud_combo.currentText()
            )

            self.serial_port = serial.Serial(
                port=port_name,
                baudrate=baud,
                timeout=0,
                write_timeout=1
            )

            self.serial_rx_buffer = b""

            self.connect_button.setText(
                "Disconnect"
            )

            self.serial_timer.start()

            self.log_response(
                f"Connected to {port_name} at {baud} baud."
            )

            self.statusBar().showMessage(
                f"Connected to {port_name}."
            )

        except Exception as exc:

            self.serial_port = None

            QMessageBox.critical(
                self,
                "Serial Connection Error",
                str(exc)
            )

    def disconnect_serial(self):

        # self.pause_streaming()
        self.stop_streaming()

        self.serial_timer.stop()

        if self.serial_port:

            try:

                if self.serial_port.is_open:
                    self.serial_port.close()

            except Exception:
                pass

        self.serial_port = None

        self.connect_button.setText(
            "Connect"
        )

        self.log_response(
            "Disconnected."
        )

        self.statusBar().showMessage(
            "Disconnected."
        )

    # ==================================================
    # INDEPENDENT SLIDER TRANSMISSION
    # ==================================================

    def slider_changed(self, value):

        position = self.slider.value()
        angle = self.angle_slider.value()

        self.slider_value_label.setText(
            f"{position} mm"
        )

        self.angle_value_label.setText(
            f"{angle}°"
        )

        # This is deliberately independent of
        # send_next_sample() and the waveform timer.

        self.send_slider_value(position, angle)

    def send_slider_value(self, position, angle):

        if (
            not self.serial_port
            or not self.serial_port.is_open
        ):
            return

        try:

            # POSITION / ANGLE SLIDER PROTOCOL:
            #
            # POS:45,ANG:-15\n
            # Position range: 0 to 90 mm.
            # Angle range: -30 to +30 degrees.
            #
            # This is separate from the waveform protocol.

            positionStr = add_zeros_to_front(str(abs(position)), 2)
            angleStr = add_zeros_to_front(str(abs(angle)), 2)

            message = (
                "POS:" 
                + positionStr
                + angleStr
                + ("1" if angle < 0 else "0")
            )

            print(message)

            self.serial_port.write(
                message.encode("ascii")
            )

        except (serial.SerialException, OSError) as exc:

            self.log_response(
                f"Slider transmission error: {exc}"
            )

    # ==================================================
    # SERIAL RESPONSE MONITOR
    # ==================================================

    def log_response(self, message):

        self.response_log.appendPlainText(
            str(message)
        )

    def read_serial(self):

        if (
            not self.serial_port
            or not self.serial_port.is_open
        ):
            return

        try:

            available = self.serial_port.in_waiting

            if available <= 0:
                return

            incoming = self.serial_port.read(
                available
            )

            self.serial_rx_buffer += incoming

            while b"\n" in self.serial_rx_buffer:

                line, self.serial_rx_buffer = (
                    self.serial_rx_buffer.split(
                        b"\n",
                        1
                    )
                )

                message = line.decode(
                    "utf-8",
                    errors="replace"
                ).rstrip("\r")

                if message:

                    self.log_response(
                        message
                    )

        except (
            serial.SerialException,
            OSError
        ) as exc:

            self.log_response(
                f"Serial read error: {exc}"
            )

            self.serial_timer.stop()

            self.pause_streaming()

    # ==================================================
    # WAVEFORM PLAYBACK
    # ==================================================

    def start_streaming(self):

        if (
            self.waveform is None
            or len(self.waveform) == 0
        ):

            QMessageBox.warning(
                self,
                "No Waveform",
                "Load an NPZ waveform first."
            )

            return

        if (
            not self.serial_port
            or not self.serial_port.is_open
        ):

            QMessageBox.warning(
                self,
                "Not Connected",
                "Connect to ESP32 first."
            )

            return

        self.rebuild_playback_waveform()

        self.sample_index = 0

        self.playing = True

        self.timer.setInterval(20)
        self.timer.start()

        self.play_button.setEnabled(False)
        self.pause_button.setEnabled(True)
        self.stop_button.setEnabled(True)

        self.statusBar().showMessage(
            "Streaming at 50 samples per second."
        )

    def pause_streaming(self):

        self.timer.stop()

        self.playing = False

        self.play_button.setEnabled(True)
        self.pause_button.setEnabled(False)

        if self.waveform is not None:

            self.stop_button.setEnabled(True)

    def stop_streaming(self):

        self.pause_streaming()

        self.sample_index = 0

        self.progress_label.setText(
            "Sample: 0"
        )

        if (
            self.serial_port
            and self.serial_port.is_open
        ):

            try:

                # Zero-speed waveform packet,
                # using the existing waveform protocol.

                self.serial_port.write(
                    ("0" + "0" + "00" + "0" + "\n").encode("ascii")
                )

            except serial.SerialException as exc:

                self.log_response(
                    f"Serial write error: {exc}"
                )

        self.stop_button.setEnabled(False)

        self.statusBar().showMessage(
            "Stopped."
        )

    # ==================================================
    # WAVEFORM SERIAL TRANSMISSION
    # ==================================================
    
    def send_next_sample(self):

        if (
            not self.playing
            or self.playback_waveform is None
        ):
            return

        if (
            not self.serial_port
            or not self.serial_port.is_open
        ):

            self.pause_streaming()

            self.statusBar().showMessage(
                "Serial connection lost."
            )

            return

        try:

            sample = self.playback_waveform[
                self.sample_index
            ]

            amplitude = self.amplitude_spin.value()

            # Normalized sample multiplied by amplitude.

            speed = int(
                round(
                    np.clip(
                        sample,
                        -1.0,
                        1.0
                    ) * amplitude
                )
            )

            # HARD SAFETY LIMIT:
            #
            # Ensures the output never exceeds
            # the amplitude setting, even if
            # waveform data is unusual.

            speed = max(
                -amplitude,
                min(amplitude, speed)
            )

            # EXISTING WAVEFORM PROTOCOL:
            #
            # Keep this formatting unchanged.

            speedOut = add_zeros_to_front(str(abs(speed)), 3)

            message = (
                speedOut
                + ("1" if speed > 0 else "0")
                + "00"
                + "0"
                + "\n"
            )

            # print(message)

            #  message = (
            #     f"{speed}"
            #     + ("1" if speed > 0 else "0")
            #     + "00"
            #     + "0"
            #     + "\n"
            # )

            #start waveform special communication to center the probe. We know that the speed is at its highest 
            # when its relative maximum (where the second derivative is most likely to be zero)
            if (speed >= self.amplitude_spin.value()):
                message1 = "BEGIN\n"

                self.serial_port.write(
                    message1.encode("ascii")
                )
                print("Begin sending waveform")
            else:
                self.serial_port.write(
                    message.encode("ascii")
                )

            self.sample_index = (
                self.sample_index + 1
            ) % len(self.playback_waveform)

            self.progress_label.setText(
                f"Sample: {self.sample_index} / "
                f"{len(self.playback_waveform)}"
            )

        except (
            serial.SerialException,
            OSError
        ) as exc:

            self.pause_streaming()

            self.log_response(
                f"Serial write error: {exc}"
            )

    # ==================================================
    # CLEANUP
    # ==================================================

    def closeEvent(self, event):

        self.timer.stop()
        self.serial_timer.stop()

        if (
            self.serial_port
            and self.serial_port.is_open
        ):

            try:

                self.serial_port.write(
                    ("0" + "0" + "00" + "0" + "\n").encode("ascii")
                )

                self.serial_port.close()

            except Exception:
                pass

        event.accept()


# ==================================================
# APPLICATION ENTRY POINT
# ==================================================

def main():

    app = QApplication(sys.argv)

    window = WaveformStreamer()

    window.show()

    sys.exit(
        app.exec()
    )


if __name__ == "__main__":
    main()
