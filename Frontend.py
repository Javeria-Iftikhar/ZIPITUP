import sys
import os
import wave
import struct
import math
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                              QHBoxLayout, QLabel, QPushButton, QFrame, QStackedWidget, 
                              QScrollArea, QFileDialog, QMessageBox, QProgressDialog)
from PyQt6.QtCore import Qt, QSize, QPropertyAnimation, QEasingCurve, QRect, QTimer, QThread, pyqtSignal, QUrl
from PyQt6.QtGui import QPixmap, QIcon, QPalette, QColor, QPainter
from PyQt6.QtMultimedia import QSoundEffect

# Import compression functions from Backend.py
from Backend import (
    encode_deflate_fixed,
    decode_deflate_fixed,
    pack_dcmp,
    unpack_dcmp,
    open_dcmp_file,
    format_size,
    DCMP_EXT,
    ensure_file_association,
)

# Centralized Style Constants
def style_message_box(msg_box, is_dark_mode=False):
    """Apply enhanced theme-appropriate styling to a message box"""
    if is_dark_mode:
        msg_box.setStyleSheet("""
            QMessageBox {
                background-color: #1A1F14;
                border: 3px solid #8B9456;
                border-radius: 12px;
            }
            QMessageBox QLabel {
                color: #E8DCC8;
                font-size: 16px;
                font-weight: 500;
                padding: 15px;
                line-height: 1.6;
            }
            QMessageBox QPushButton {
                background-color: #8B9456;
                color: #F5F5DC;
                border: none;
                border-radius: 8px;
                padding: 12px 30px;
                font-size: 15px;
                font-weight: bold;
                min-width: 90px;
                min-height: 40px;
            }
            QMessageBox QPushButton:hover {
                background-color: #9BAB5F;
            }
            QMessageBox QPushButton:pressed {
                background-color: #6B7446;
            }
        """)
    else:
        msg_box.setStyleSheet("""
            QMessageBox {
                background-color: #F5F5DC;
                border: 3px solid #8B9456;
                border-radius: 12px;
            }
            QMessageBox QLabel {
                color: #2C3E1F;
                font-size: 16px;
                font-weight: 500;
                padding: 15px;
                line-height: 1.6;
            }
            QMessageBox QPushButton {
                background-color: #8B9456;
                color: #F5F5DC;
                border: none;
                border-radius: 8px;
                padding: 12px 30px;
                font-size: 15px;
                font-weight: bold;
                min-width: 90px;
                min-height: 40px;
            }
            QMessageBox QPushButton:hover {
                background-color: #9BAB5F;
            }
            QMessageBox QPushButton:pressed {
                background-color: #6B7446;
            }
        """)


def generate_click_sound():
    """Generate a simple click sound wav file if it doesn't exist"""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    sound_path = os.path.join(script_dir, "click_sound.wav")
    
    if not os.path.exists(sound_path):
        sample_rate = 44100
        duration = 0.15
        frequency = 1000
        num_samples = int(sample_rate * duration)
        samples = []
        for i in range(num_samples):
            envelope = math.exp(-8 * i / num_samples)
            sample = envelope * (
                math.sin(2 * math.pi * frequency * i / sample_rate) * 0.7 +
                math.sin(4 * math.pi * frequency * i / sample_rate) * 0.3
            )
            samples.append(int(sample * 32767 * 0.5))
        
        try:
            with wave.open(sound_path, 'w') as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(sample_rate)
                for sample in samples:
                    wav_file.writeframes(struct.pack('<h', sample))
        except:
            pass
    
    return sound_path


# ─────────────────────────────────────────────────────────────────────────────
# Background worker threads
# ─────────────────────────────────────────────────────────────────────────────

class CompressionThread(QThread):
    """
    Worker thread for compression.

    Reads the selected file, calls pack_dcmp() to produce a .dcmp container,
    and emits the result together with sizing statistics.

    Signals:
        finished(dcmp_bytes, original_size, compressed_size, output_path)
        error(message)
    """
    finished = pyqtSignal(bytes, int, int, str)
    error    = pyqtSignal(str)

    def __init__(self, file_path: str):
        super().__init__()
        self.file_path = file_path

    def run(self):
        try:
            with open(self.file_path, "rb") as fh:
                data = fh.read()

            original_size = len(data)

            # Build the .dcmp container (includes compress step)
            dcmp_bytes = pack_dcmp(self.file_path, data)

            compressed_size = len(dcmp_bytes)

            # Determine output path (same folder, same base name, .dcmp extension)
            base_name   = os.path.splitext(os.path.basename(self.file_path))[0]
            output_dir  = os.path.dirname(self.file_path)
            output_path = os.path.join(output_dir, base_name + DCMP_EXT)

            self.finished.emit(dcmp_bytes, original_size, compressed_size, output_path)

        except Exception as exc:
            self.error.emit(str(exc))


class DecompressionThread(QThread):
    """
    Worker thread for decompression of a .dcmp file chosen manually via the UI.

    Reads the .dcmp file, calls unpack_dcmp(), and emits the recovered data
    together with the original filename / extension so the caller can save
    and open the file correctly.

    Signals:
        finished(decompressed_bytes, compressed_size, decompressed_size, original_fname, original_ext)
        error(message)
    """
    finished = pyqtSignal(bytes, int, int, str, str)
    error    = pyqtSignal(str)

    def __init__(self, dcmp_path: str):
        super().__init__()
        self.dcmp_path = dcmp_path

    def run(self):
        try:
            with open(self.dcmp_path, "rb") as fh:
                dcmp_bytes = fh.read()

            compressed_size = len(dcmp_bytes)

            original_fname, original_ext, decompressed = unpack_dcmp(dcmp_bytes)

            decompressed_size = len(decompressed)
            self.finished.emit(
                decompressed, compressed_size, decompressed_size,
                original_fname, original_ext
            )

        except Exception as exc:
            self.error.emit(str(exc))


class ThemeToggleButton(QPushButton):
    """Custom toggle button for light/dark mode"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.is_dark_mode = False
        self.setFixedSize(80, 40)
        self.setCheckable(True)
        self.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
            }
        """)
        
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Draw track
        if self.is_dark_mode:
            track_color = QColor("#2C3E1F")
        else:
            track_color = QColor("#8B9456")
            
        painter.setBrush(track_color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(0, 0, 80, 40, 20, 20)
        
        # Draw thumb
        thumb_color = QColor("#F5F5DC") if not self.is_dark_mode else QColor("#D4C5A9")
        painter.setBrush(thumb_color)
        
        thumb_x = 45 if self.is_dark_mode else 5
        painter.drawEllipse(thumb_x, 5, 30, 30)
        
        # Draw icons
        painter.setPen(QColor("#2C2C2C") if not self.is_dark_mode else QColor("#F5F5DC"))
        font = painter.font()
        font.setPointSize(12)
        painter.setFont(font)
        
        if self.is_dark_mode:
            painter.drawText(10, 26, "☀")
        else:
            painter.drawText(53, 26, "🌙")


class SplashScreen(QWidget):
    """Splash screen that shows for 5 seconds"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_ui()
    
    def init_ui(self):
        """Initialize splash screen UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setSpacing(30)
        
        layout.addStretch(2)
        
        logo_container = QVBoxLayout()
        logo_container.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_container.setSpacing(10)
        
        self.logo_image = QLabel()
        self.logo_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        script_dir = os.path.dirname(os.path.abspath(__file__))
        logo_path = os.path.join(script_dir, "logo.png")
        if os.path.exists(logo_path):
            pixmap = QPixmap(logo_path)
            scaled_pixmap = pixmap.scaled(300, 200, 
                                          Qt.AspectRatioMode.KeepAspectRatio, 
                                          Qt.TransformationMode.SmoothTransformation)
            self.logo_image.setPixmap(scaled_pixmap)
        
        logo_container.addWidget(self.logo_image)
        
        self.logo_text = QLabel("ZIPITUP")
        self.logo_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.logo_text.setStyleSheet("""
            QLabel {
                font-size: 80px;
                font-weight: bold;
                color: #8B9456;
                letter-spacing: 2px;
                margin-top: 10px;
            }
        """)
        
        logo_container.addWidget(self.logo_text)
        
        self.tagline = QLabel("Compress your files with ease")
        self.tagline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tagline.setStyleSheet("""
            QLabel {
                font-size: 20px;
                color: #6B7446;
                margin-top: 20px;
            }
        """)
        logo_container.addWidget(self.tagline)
        
        layout.addLayout(logo_container)
        layout.addStretch(3)


class ViewCompressedFilesScreen(QWidget):
    """Screen to view all compressed files created during this session"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.main_window = parent
        self.compressed_files_list = []  # List to store compressed file info
        self.init_ui()
    
    def _style_message_box(self, msg_box):
        """Apply theme-appropriate styling to a message box"""
        is_dark = self.main_window.is_dark_mode if hasattr(self.main_window, 'is_dark_mode') else False
        style_message_box(msg_box, is_dark)
    
    def init_ui(self):
        """Initialize view compressed files screen UI"""
        main_container_layout = QVBoxLayout(self)
        main_container_layout.setContentsMargins(0, 0, 0, 0)
        
        # Scrollable content widget
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setStyleSheet("""
            QScrollArea {
                border: none;
                background-color: transparent;
            }
            QScrollBar:vertical {
                background-color: transparent;
                width: 12px;
                margin: 0px;
            }
            QScrollBar::handle:vertical {
                background-color: #8B9456;
                border-radius: 6px;
                min-height: 20px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #9BAB5F;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: none;
            }
        """)
        
        self.content_widget = QWidget()
        self.content_widget.setStyleSheet("background-color: #F5F5DC;")
        layout = QVBoxLayout(self.content_widget)
        layout.setContentsMargins(40, 30, 40, 40)
        layout.setSpacing(20)
        
        # Header with logo and name
        header_layout = QHBoxLayout()
        header_layout.setSpacing(15)
        
        self.header_logo = QLabel()
        self.header_logo.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        script_dir = os.path.dirname(os.path.abspath(__file__))
        logo_path = os.path.join(script_dir, "logo.png")
        if os.path.exists(logo_path):
            pixmap = QPixmap(logo_path)
            scaled_pixmap = pixmap.scaled(60, 60, 
                                          Qt.AspectRatioMode.KeepAspectRatio, 
                                          Qt.TransformationMode.SmoothTransformation)
            self.header_logo.setPixmap(scaled_pixmap)
        header_layout.addWidget(self.header_logo)
        
        self.title = QLabel("View Compressed Files")
        self.title.setStyleSheet("""
            QLabel {
                font-size: 32px;
                font-weight: bold;
                color: #8B9456;
                margin-left: 10px;
            }
        """)
        header_layout.addWidget(self.title)
        
        header_layout.addStretch()
        
        layout.addLayout(header_layout)
        
        # Separator line
        self.separator = QFrame()
        self.separator.setFrameShape(QFrame.Shape.HLine)
        self.separator.setStyleSheet("background-color: #8B9456; max-height: 2px;")
        layout.addWidget(self.separator)
        
        layout.addSpacing(20)
        
        # Files container
        self.files_container = QVBoxLayout()
        self.files_container.setSpacing(15)
        
        # Empty state message
        self.empty_message = QLabel("📭 No compressed files yet\n\nCompress some files to see them here!")
        self.empty_message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_message.setStyleSheet("""
            QLabel {
                font-size: 20px;
                color: #6B7446;
                padding: 60px;
                background-color: rgba(139, 148, 86, 0.1);
                border-radius: 10px;
                border: 2px dashed #8B9456;
            }
        """)
        self.files_container.addWidget(self.empty_message)
        
        layout.addLayout(self.files_container)
        layout.addStretch()
        
        # Back button
        self.back_btn = QPushButton("← Back to Main Menu")
        self.back_btn.setMinimumHeight(60)
        self.back_btn.setMaximumWidth(400)
        self.back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_btn.setStyleSheet("""
            QPushButton {
                background-color: #8B9456;
                color: #F5F5DC;
                border: none;
                border-radius: 10px;
                padding: 15px;
                font-size: 18px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #9BAB5F;
            }
            QPushButton:pressed {
                background-color: #6B7446;
            }
        """)
        
        back_layout = QHBoxLayout()
        back_layout.addStretch()
        back_layout.addWidget(self.back_btn)
        back_layout.addStretch()
        layout.addLayout(back_layout)
        
        self.scroll_area.setWidget(self.content_widget)
        main_container_layout.addWidget(self.scroll_area)
    
    def add_compressed_file(self, file_info):
        """Add a compressed file to the list"""
        self.compressed_files_list.append(file_info)
        self.refresh_file_list()
    
    def refresh_file_list(self):
        """Refresh the display of compressed files"""
        # Clear existing file widgets (except empty message)
        while self.files_container.count() > 0:
            item = self.files_container.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        
        # Check if dark mode is active
        is_dark = self.main_window.is_dark_mode if hasattr(self.main_window, 'is_dark_mode') else False
        
        if not self.compressed_files_list:
            # Show enhanced empty message
            self.empty_message = QLabel("📭\n\nNo Compressed Files Yet\n\nStart compressing files to see your history here!")
            self.empty_message.setAlignment(Qt.AlignmentFlag.AlignCenter)
            
            if is_dark:
                self.empty_message.setStyleSheet("""
                    QLabel {
                        font-size: 22px;
                        color: #FFFFFF !important;
                        padding: 80px 40px;
                        background-color: rgba(139, 148, 86, 0.4);
                        border-radius: 15px;
                        border: 3px dashed rgb(168, 184, 114);
                        line-height: 1.8;
                        font-weight: 600;
                    }
                """)
                # Force the text color using QPalette to ensure visibility
                palette = self.empty_message.palette()
                palette.setColor(self.empty_message.foregroundRole(), QColor(255, 255, 255))
                self.empty_message.setPalette(palette)
            else:
                self.empty_message.setStyleSheet("""
                    QLabel {
                        font-size: 22px;
                        color: rgb(44, 62, 31);
                        padding: 80px 40px;
                        background-color: rgba(139, 148, 86, 0.15);
                        border-radius: 15px;
                        border: 3px dashed #8B9456;
                        line-height: 1.8;
                        font-weight: 500;
                    }
                """)
            self.files_container.addWidget(self.empty_message)
        else:
            # Display all compressed files
            for idx, file_info in enumerate(reversed(self.compressed_files_list), 1):
                file_widget = self.create_file_widget(file_info, len(self.compressed_files_list) - idx + 1)
                self.files_container.addWidget(file_widget)
    
    def create_file_widget(self, file_info, number):
        """Create a widget for displaying file information"""
        # Check if dark mode is active
        is_dark = self.main_window.is_dark_mode if hasattr(self.main_window, 'is_dark_mode') else False
        
        widget = QFrame()
        if is_dark:
            widget.setStyleSheet("""
                QFrame {
                    background-color: rgba(139, 148, 86, 0.45);
                    border-radius: 12px;
                    border: 2px solid #A8B872;
                    padding: 20px;
                    color: white;
                }
                QFrame:hover {
                    background-color: rgba(139, 148, 86, 0.5);
                    border: 2px solid #B8C882;
                }
                QLabel {
                    color: white;
                }
            """)
        else:
            widget.setStyleSheet("""
                QFrame {
                    background-color: rgba(139, 148, 86, 0.18);
                    border-radius: 12px;
                    border: 2px solid #8B9456;
                    padding: 20px;
                }
                QFrame:hover {
                    background-color: rgba(139, 148, 86, 0.25);
                    border: 2px solid #9BAB5F;
                }
            """)
        
        layout = QVBoxLayout(widget)
        layout.setSpacing(10)
        
        # File number and name
        header_layout = QHBoxLayout()
        number_label = QLabel(f"#{number}")
        if is_dark:
            number_label.setStyleSheet("""
                QLabel {
                    font-size: 20px;
                    font-weight: bold;
                    color: #F5F5DC;
                    background-color: #8B9456;
                    padding: 8px 16px;
                    border-radius: 18px;
                }
            """)
        else:
            number_label.setStyleSheet("""
                QLabel {
                    font-size: 20px;
                    font-weight: bold;
                    color: #F5F5DC;
                    background-color: #8B9456;
                    padding: 8px 16px;
                    border-radius: 18px;
                }
            """)
        header_layout.addWidget(number_label)
        
        name_label = QLabel(f"📄 {file_info['original_name']}")
        if is_dark:
            name_label.setStyleSheet("""
                QLabel {
                    font-size: 19px;
                    font-weight: bold;
                    color: white !important;
                    margin-left: 10px;
                }
            """)
        else:
            name_label.setStyleSheet("""
                QLabel {
                    font-size: 19px;
                    font-weight: bold;
                    color: rgb(44, 62, 31);
                    margin-left: 10px;
                }
            """)
        header_layout.addWidget(name_label)
        header_layout.addStretch()
        
        layout.addLayout(header_layout)
        
        # File statistics
        stats_text = (
            f"📊 Original Size: {file_info['original_size']}\n"
            f"🗜️ Compressed Size: {file_info['compressed_size']}\n"
            f"📈 Compression Ratio: {file_info['ratio']:.2f}% smaller\n"
            f"💾 Saved as: {file_info['compressed_name']}"
        )
        
        stats_label = QLabel(stats_text)
        if is_dark:
            stats_label.setStyleSheet("""
                QLabel {
                    font-size: 15px;
                    color: white !important;
                    padding: 15px;
                    background-color: rgba(107, 116, 70, 0.5);
                    border-radius: 8px;
                    line-height: 1.8;
                    font-weight: 600;
                    border: 1px solid rgba(168, 184, 114, 0.6);
                }
            """)
        else:
            stats_label.setStyleSheet("""
                QLabel {
                    font-size: 15px;
                    color: rgb(44, 62, 31);
                    padding: 15px;
                    background-color: rgba(255, 255, 255, 0.7);
                    border-radius: 8px;
                    line-height: 1.8;
                    font-weight: 500;
                    border: 1px solid rgba(139, 148, 86, 0.3);
                }
            """)
        layout.addWidget(stats_label)
        
        # File path (clickable to open location)
        path_layout = QHBoxLayout()
        path_label = QLabel(f"📁 Location: {file_info['file_path']}")
        if is_dark:
            path_label.setStyleSheet("""
                QLabel {
                    font-size: 13px;
                    color: white !important;
                    padding: 8px;
                    font-weight: 500;
                }
            """)
        else:
            path_label.setStyleSheet("""
                QLabel {
                    font-size: 13px;
                    color: rgb(107, 116, 70);
                    padding: 8px;
                    font-weight: 500;
                }
            """)
        path_label.setWordWrap(True)
        path_layout.addWidget(path_label)
        
        open_btn = QPushButton("Open Folder")
        open_btn.setMaximumWidth(120)
        open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_btn.clicked.connect(lambda: self.open_file_location(file_info['file_path']))
        # Add sound effect to button
        if hasattr(self.main_window, 'play_click_sound'):
            open_btn.clicked.connect(self.main_window.play_click_sound)
        open_btn.setStyleSheet("""
            QPushButton {
                background-color: #8B9456;
                color: #F5F5DC;
                border: none;
                border-radius: 5px;
                padding: 8px 15px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #9BAB5F;
            }
            QPushButton:pressed {
                background-color: #6B7446;
            }
        """)
        path_layout.addWidget(open_btn)
        
        layout.addLayout(path_layout)
        
        return widget
    
    def open_file_location(self, file_path):
        """Open the folder containing the file"""
        import subprocess
        import platform
        
        folder_path = os.path.dirname(file_path)
        
        try:
            if platform.system() == "Windows":
                subprocess.run(['explorer', folder_path])
            elif platform.system() == "Darwin":  # macOS
                subprocess.run(['open', folder_path])
            else:  # Linux
                subprocess.run(['xdg-open', folder_path])
        except Exception as e:
            msg_box = QMessageBox(self)
            msg_box.setIcon(QMessageBox.Icon.Warning)
            msg_box.setWindowTitle("Cannot Open Folder")
            msg_box.setText(f"Could not open the folder:\n{str(e)}")
            self._style_message_box(msg_box)
            msg_box.exec()


class HelpAboutScreen(QWidget):
    """Help/About screen with app information"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.main_window = parent
        self.init_ui()
    
    def init_ui(self):
        """Initialize help/about screen UI"""
        main_container_layout = QVBoxLayout(self)
        main_container_layout.setContentsMargins(0, 0, 0, 0)
        
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setStyleSheet("""
            QScrollArea {
                border: none;
                background-color: transparent;
            }
            QScrollBar:vertical {
                background-color: transparent;
                width: 12px;
                margin: 0px;
            }
            QScrollBar::handle:vertical {
                background-color: #8B9456;
                border-radius: 6px;
                min-height: 20px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #9BAB5F;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: none;
            }
        """)
        
        self.content_widget = QWidget()
        self.content_widget.setStyleSheet("background-color: #F5F5DC;")
        layout = QVBoxLayout(self.content_widget)
        layout.setContentsMargins(40, 30, 40, 40)
        layout.setSpacing(20)
        
        header_layout = QHBoxLayout()
        header_layout.setSpacing(15)
        
        self.header_logo = QLabel()
        self.header_logo.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        script_dir = os.path.dirname(os.path.abspath(__file__))
        logo_path = os.path.join(script_dir, "logo.png")
        if os.path.exists(logo_path):
            pixmap = QPixmap(logo_path)
            scaled_pixmap = pixmap.scaled(60, 60, 
                                          Qt.AspectRatioMode.KeepAspectRatio, 
                                          Qt.TransformationMode.SmoothTransformation)
            self.header_logo.setPixmap(scaled_pixmap)
        header_layout.addWidget(self.header_logo)
        
        self.title = QLabel("Help & About")
        self.title.setStyleSheet("""
            QLabel {
                font-size: 32px;
                font-weight: bold;
                color: #8B9456;
                margin-left: 10px;
            }
        """)
        header_layout.addWidget(self.title)
        
        header_layout.addStretch()
        
        layout.addLayout(header_layout)
        
        self.separator = QFrame()
        self.separator.setFrameShape(QFrame.Shape.HLine)
        self.separator.setStyleSheet("background-color: #8B9456; max-height: 2px;")
        layout.addWidget(self.separator)
        
        layout.addSpacing(20)
        
        self.purpose_title = QLabel("📋 Purpose")
        self.purpose_title.setStyleSheet("""
            QLabel {
                font-size: 24px;
                font-weight: bold;
                color: #8B9456;
            }
        """)
        layout.addWidget(self.purpose_title)
        
        self.purpose_text = QLabel(
            "ZIPITUP is a powerful file compression application designed to help you "
            "compress and decompress files with ease. Save storage space and transfer "
            "files faster with our intuitive compression tool."
        )
        self.purpose_text.setWordWrap(True)
        self.purpose_text.setStyleSheet("""
            QLabel {
                font-size: 16px;
                color: #2C3E1F;
                padding: 10px 10px 20px 10px;
            }
        """)
        layout.addWidget(self.purpose_text)
        
        self.howto_title = QLabel("💡 How to Use")
        self.howto_title.setStyleSheet("""
            QLabel {
                font-size: 24px;
                font-weight: bold;
                color: #8B9456;
            }
        """)
        layout.addWidget(self.howto_title)
        
        self.howto_text = QLabel()
        self.howto_text.setText(
            "1. <b>Compress File:</b> Select a file type, choose your file, and click 'Compress File' "
            "to create a <b>.dcmp</b> compressed file<br><br>"
            "2. <b>Auto-Open:</b> Double-click any <b>.dcmp</b> file directly from Windows File Explorer "
            "– ZIPITUP will automatically decompress it and open the original file<br><br>"
            "3. <b>View Results:</b> See compression statistics including original size, compressed size, "
            "and compression ratio<br><br>"
            "4. <b>Theme Toggle:</b> Switch between light and dark mode using the toggle in the top-right corner"
        )
        self.howto_text.setWordWrap(True)
        self.howto_text.setStyleSheet("""
            QLabel {
                font-size: 16px;
                color: #2C3E1F;
                padding: 10px 10px 20px 10px;
            }
        """)
        layout.addWidget(self.howto_text)
        
        self.dev_title = QLabel("👥 Developed By")
        self.dev_title.setStyleSheet("""
            QLabel {
                font-size: 24px;
                font-weight: bold;
                color: #8B9456;
            }
        """)
        layout.addWidget(self.dev_title)
        
        self.dev_text = QLabel()
        self.dev_text.setText(
            "• Shanzeh Zaman<br>"
            "• Zerwa Ilyas<br>"
            "• Javeria Iftikhar<br>"
            "• Hiba Khan"
        )
        self.dev_text.setWordWrap(True)
        self.dev_text.setStyleSheet("""
            QLabel {
                font-size: 18px;
                color: #2C3E1F;
                padding: 10px 10px 30px 10px;
                font-weight: 500;
            }
        """)
        layout.addWidget(self.dev_text)
        
        layout.addStretch()
        
        self.back_btn = QPushButton("← Back to Main Menu")
        self.back_btn.setMinimumHeight(60)
        self.back_btn.setMaximumWidth(400)
        self.back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_btn.setStyleSheet("""
            QPushButton {
                background-color: #8B9456;
                color: #F5F5DC;
                border: none;
                border-radius: 10px;
                padding: 15px;
                font-size: 18px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #9BAB5F;
            }
            QPushButton:pressed {
                background-color: #6B7446;
            }
        """)
        
        back_layout = QHBoxLayout()
        back_layout.addStretch()
        back_layout.addWidget(self.back_btn)
        back_layout.addStretch()
        layout.addLayout(back_layout)
        
        self.scroll_area.setWidget(self.content_widget)
        main_container_layout.addWidget(self.scroll_area)


class CompressFileScreen(QWidget):
    """Compress file screen with file type options"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.main_window = parent
        self.init_ui()
    
    def init_ui(self):
        """Initialize compress file screen UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 30, 40, 40)
        layout.setSpacing(30)
        
        header_layout = QHBoxLayout()
        header_layout.setSpacing(15)
        
        self.header_logo = QLabel()
        self.header_logo.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        script_dir = os.path.dirname(os.path.abspath(__file__))
        logo_path = os.path.join(script_dir, "logo.png")
        if os.path.exists(logo_path):
            pixmap = QPixmap(logo_path)
            scaled_pixmap = pixmap.scaled(80, 80, 
                                          Qt.AspectRatioMode.KeepAspectRatio, 
                                          Qt.TransformationMode.SmoothTransformation)
            self.header_logo.setPixmap(scaled_pixmap)
        header_layout.addWidget(self.header_logo)
        
        self.app_name = QLabel("ZIPITUP")
        self.app_name.setStyleSheet("""
            QLabel {
                font-size: 36px;
                font-weight: bold;
                color: #8B9456;
                margin-left: 10px;
            }
        """)
        header_layout.addWidget(self.app_name)
        
        header_layout.addStretch()
        
        layout.addLayout(header_layout)
        
        self.separator = QFrame()
        self.separator.setFrameShape(QFrame.Shape.HLine)
        self.separator.setStyleSheet("background-color: #8B9456; max-height: 2px;")
        layout.addWidget(self.separator)
        
        title_label = QLabel("Select File Type to Compress")
        self.title_label = title_label
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label.setStyleSheet("""
            QLabel {
                font-size: 28px;
                font-weight: bold;
                color: #8B9456;
                margin: 20px 0;
            }
        """)
        layout.addWidget(title_label)
        
        file_types = ["DOCX", "CSV", "JSON", "XLSX", "BMP", "AVI", "PY", "MD"]
        file_icons = ["📄", "📊", "📋", "📗", "🖼️", "🎬", "🐍", "📝"]
        
        self.file_buttons = []
        
        buttons_layout = QHBoxLayout()
        buttons_layout.setSpacing(30)
        
        left_column = QVBoxLayout()
        left_column.setSpacing(15)
        for i in range(4):
            btn = self.create_file_type_button(file_types[i], file_icons[i])
            left_column.addWidget(btn)
            self.file_buttons.append(btn)
        
        right_column = QVBoxLayout()
        right_column.setSpacing(15)
        for i in range(4, 8):
            btn = self.create_file_type_button(file_types[i], file_icons[i])
            right_column.addWidget(btn)
            self.file_buttons.append(btn)
        
        buttons_layout.addStretch()
        buttons_layout.addLayout(left_column)
        buttons_layout.addSpacing(20)
        buttons_layout.addLayout(right_column)
        buttons_layout.addStretch()
        
        layout.addLayout(buttons_layout)
        layout.addSpacing(30)

        self.back_btn = QPushButton("← Back to Main Menu")
        self.back_btn.setMinimumHeight(60)
        self.back_btn.setMinimumWidth(300)
        self.back_btn.setMaximumWidth(400)
        self.back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_btn.setStyleSheet("""
            QPushButton {
                background-color: #8B9456;
                color: #F5F5DC;
                border: none;
                border-radius: 10px;
                padding: 15px;
                font-size: 18px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #9BAB5F;
            }
            QPushButton:pressed {
                background-color: #6B7446;
            }
        """)

        back_layout = QHBoxLayout()
        back_layout.addStretch()
        back_layout.addWidget(self.back_btn)
        back_layout.addStretch()
        layout.addLayout(back_layout)
        layout.addStretch(1)
    
    def create_file_type_button(self, file_type, icon):
        """Create a styled file type button"""
        button = QPushButton(f"{icon}  {file_type}")
        button.setMinimumHeight(70)
        button.setMinimumWidth(250)
        button.setMaximumWidth(350)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setStyleSheet("""
            QPushButton {
                background-color: #8B9456;
                color: #F5F5DC;
                border: none;
                border-radius: 10px;
                padding: 20px 30px;
                font-size: 24px;
                font-weight: bold;
                text-align: center;
            }
            QPushButton:hover {
                background-color: #9BAB5F;
            }
            QPushButton:pressed {
                background-color: #6B7446;
            }
        """)
        return button


class FileCompressionScreen(QWidget):
    """Screen for selecting and compressing a specific file type"""
    def __init__(self, file_type, parent=None):
        super().__init__(parent)
        self.file_type   = file_type
        self.selected_file      = None
        self.compressed_file    = None   # path to the saved .dcmp file
        self.original_extension = None
        self.main_window        = parent
        self.compression_thread = None
        self.init_ui()
    
    def _style_message_box(self, msg_box):
        """Apply theme-appropriate styling to a message box"""
        is_dark = self.main_window.is_dark_mode if hasattr(self.main_window, 'is_dark_mode') else False
        style_message_box(msg_box, is_dark)
    
    def init_ui(self):
        """Initialize file compression screen UI"""
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setStyleSheet("""
            QScrollArea {
                border: none;
                background: transparent;
            }
            QScrollBar:vertical {
                background-color: transparent;
                width: 12px;
                margin: 0px;
            }
            QScrollBar::handle:vertical {
                background-color: #8B9456;
                border-radius: 6px;
                min-height: 20px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #9BAB5F;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: none;
            }
        """)
        
        self.scroll_widget = QWidget()
        layout = QVBoxLayout(self.scroll_widget)
        layout.setContentsMargins(40, 30, 40, 40)
        layout.setSpacing(30)
        
        header_layout = QHBoxLayout()
        header_layout.setSpacing(15)
        
        self.header_logo = QLabel()
        self.header_logo.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        script_dir = os.path.dirname(os.path.abspath(__file__))
        logo_path = os.path.join(script_dir, "logo.png")
        if os.path.exists(logo_path):
            pixmap = QPixmap(logo_path)
            scaled_pixmap = pixmap.scaled(80, 80, 
                                          Qt.AspectRatioMode.KeepAspectRatio, 
                                          Qt.TransformationMode.SmoothTransformation)
            self.header_logo.setPixmap(scaled_pixmap)
        header_layout.addWidget(self.header_logo)
        
        self.app_name = QLabel("ZIPITUP")
        self.app_name.setStyleSheet("""
            QLabel {
                font-size: 36px;
                font-weight: bold;
                color: #8B9456;
                margin-left: 10px;
            }
        """)
        header_layout.addWidget(self.app_name)
        
        header_layout.addStretch()
        
        layout.addLayout(header_layout)
        
        self.separator = QFrame()
        self.separator.setFrameShape(QFrame.Shape.HLine)
        self.separator.setStyleSheet("background-color: #8B9456; max-height: 2px;")
        layout.addWidget(self.separator)
        
        layout.addStretch(1)
        
        center_layout = QVBoxLayout()
        center_layout.setSpacing(30)
        center_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        title_label = QLabel(f"Compress {self.file_type} File")
        self.title_label = title_label
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label.setStyleSheet("""
            QLabel {
                font-size: 32px;
                font-weight: bold;
                color: #8B9456;
                margin-bottom: 20px;
            }
        """)
        center_layout.addWidget(title_label)
        
        self.file_label = QLabel("No file selected")
        self.file_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.file_label.setWordWrap(True)
        self.file_label.setStyleSheet("""
            QLabel {
                font-size: 18px;
                color: #6B7446;
                padding: 15px;
                background-color: rgba(139, 148, 86, 0.1);
                border-radius: 8px;
                min-width: 400px;
            }
        """)
        center_layout.addWidget(self.file_label)
        
        # Statistics label (hidden initially)
        self.stats_label = QLabel("")
        self.stats_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stats_label.setWordWrap(True)
        self.stats_label.setStyleSheet("""
            QLabel {
                font-size: 16px;
                color: #2C3E1F;
                padding: 15px;
                background-color: rgba(139, 148, 86, 0.15);
                border-radius: 8px;
                min-width: 400px;
                font-weight: 500;
            }
        """)
        self.stats_label.hide()
        center_layout.addWidget(self.stats_label)
        
        self.select_btn = QPushButton("📁 Select File")
        self.select_btn.setMinimumHeight(70)
        self.select_btn.setMinimumWidth(300)
        self.select_btn.setMaximumWidth(400)
        self.select_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.select_btn.clicked.connect(self.select_file)
        self.select_btn.setStyleSheet("""
            QPushButton {
                background-color: #8B9456;
                color: #F5F5DC;
                border: none;
                border-radius: 10px;
                padding: 20px;
                font-size: 22px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #9BAB5F;
            }
            QPushButton:pressed {
                background-color: #6B7446;
            }
        """)
        center_layout.addWidget(self.select_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        
        self.compress_btn = QPushButton("🗜️ Compress File")
        self.compress_btn.setMinimumHeight(70)
        self.compress_btn.setMinimumWidth(300)
        self.compress_btn.setMaximumWidth(400)
        self.compress_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.compress_btn.setEnabled(False)
        self.compress_btn.clicked.connect(self.compress_file)
        self.compress_btn.setStyleSheet("""
            QPushButton {
                background-color: #6B7446;
                color: #F5F5DC;
                border: none;
                border-radius: 10px;
                padding: 20px;
                font-size: 22px;
                font-weight: bold;
            }
            QPushButton:enabled {
                background-color: #8B9456;
            }
            QPushButton:enabled:hover {
                background-color: #9BAB5F;
            }
            QPushButton:enabled:pressed {
                background-color: #6B7446;
            }
            QPushButton:disabled {
                background-color: #A9A9A9;
                color: #D3D3D3;
            }
        """)
        center_layout.addWidget(self.compress_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        center_layout.addSpacing(20)

        self.back_btn = QPushButton("← Back")
        self.back_btn.setMinimumHeight(60)
        self.back_btn.setMinimumWidth(300)
        self.back_btn.setMaximumWidth(400)
        self.back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_btn.setStyleSheet("""
            QPushButton {
                background-color: #8B9456;
                color: #F5F5DC;
                border: none;
                border-radius: 10px;
                padding: 15px;
                font-size: 18px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #9BAB5F;
            }
            QPushButton:pressed {
                background-color: #6B7446;
            }
        """)
        center_layout.addWidget(self.back_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        layout.addLayout(center_layout)
        layout.addStretch(1)
        
        self.scroll_area.setWidget(self.scroll_widget)
        main_layout.addWidget(self.scroll_area)
    
    def select_file(self):
        """Open file dialog to select a file"""
        compressed_exts = {
            ".jpg", ".jpeg", ".png", ".gif", ".tif", ".tiff",
            ".mp3", ".mp4", ".mkv", ".mov", ".flac", ".zip",
            ".rar", ".7z", ".gz", ".bz2", ".xz", ".tar", ".pdf",
            ".ogg", ".webm", ".iso", ".webp"
        }
        
        file_filter = f"{self.file_type} Files (*.{self.file_type.lower()});;All Files (*.*)"
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            f"Select {self.file_type} File",
            "",
            file_filter
        )
        
        if file_path:
            # Check if file is already compressed format
            file_ext = os.path.splitext(file_path)[1].lower()
            if file_ext in compressed_exts:
                msg_box = QMessageBox(self)
                msg_box.setIcon(QMessageBox.Icon.Warning)
                msg_box.setWindowTitle("Unsupported Format")
                msg_box.setText(f"'{file_ext}' files are already compressed formats and cannot be compressed further.")
                self._style_message_box(msg_box)
                msg_box.exec()
                return
            
            self.selected_file      = file_path
            self.original_extension = file_ext
            file_name               = os.path.basename(file_path)
            self.file_label.setText(f"Selected: {file_name}")
            
            # Apply theme-appropriate styling for selected file
            is_dark = self.main_window.is_dark_mode if hasattr(self.main_window, 'is_dark_mode') else False
            if is_dark:
                self.file_label.setStyleSheet("""
                    QLabel {
                        font-size: 18px;
                        color: #E8DCC8;
                        padding: 15px;
                        background-color: rgba(139, 148, 86, 0.35);
                        border-radius: 8px;
                        min-width: 400px;
                        font-weight: 500;
                        border: 2px solid #9BAB5F;
                    }
                """)
            else:
                self.file_label.setStyleSheet("""
                    QLabel {
                        font-size: 18px;
                        color: #2C3E1F;
                        padding: 15px;
                        background-color: rgba(139, 148, 86, 0.25);
                        border-radius: 8px;
                        min-width: 400px;
                        font-weight: 500;
                        border: 2px solid #8B9456;
                    }
                """)
            self.compress_btn.setEnabled(True)
            self.stats_label.hide()
            self.compressed_file = None
    
    def compress_file(self):
        """Compress the selected file and save as .dcmp"""
        if not self.selected_file:
            msg_box = QMessageBox(self)
            msg_box.setIcon(QMessageBox.Icon.Warning)
            msg_box.setWindowTitle("No File")
            msg_box.setText("Please select a file first.")
            self._style_message_box(msg_box)
            msg_box.exec()
            return
        
        # Create progress dialog
        self.progress = QProgressDialog("Compressing file...", None, 0, 0, self)
        self.progress.setWindowTitle("Compression in Progress")
        self.progress.setWindowModality(Qt.WindowModality.WindowModal)
        self.progress.setCancelButton(None)
        self.progress.setMinimumDuration(0)
        
        # Apply enhanced theme-appropriate styling
        is_dark = self.main_window.is_dark_mode if hasattr(self.main_window, 'is_dark_mode') else False
        if is_dark:
            self.progress.setStyleSheet("""
                QProgressDialog {
                    background-color: #1A1F14;
                    border: 3px solid #8B9456;
                    border-radius: 12px;
                }
                QLabel {
                    color: #E8DCC8;
                    font-size: 16px;
                    font-weight: 600;
                    padding: 10px;
                }
                QProgressBar {
                    border: 2px solid #8B9456;
                    border-radius: 8px;
                    background-color: #2C3E1F;
                    text-align: center;
                    height: 30px;
                    color: #E8DCC8;
                    font-size: 13px;
                    font-weight: bold;
                }
                QProgressBar::chunk {
                    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                                      stop:0 #8B9456, stop:1 #9BAB5F);
                    border-radius: 6px;
                }
            """)
        else:
            self.progress.setStyleSheet("""
                QProgressDialog {
                    background-color: #F5F5DC;
                    border: 3px solid #8B9456;
                    border-radius: 12px;
                }
                QLabel {
                    color: #2C3E1F;
                    font-size: 16px;
                    font-weight: 600;
                    padding: 10px;
                }
                QProgressBar {
                    border: 2px solid #8B9456;
                    border-radius: 8px;
                    background-color: rgba(139, 148, 86, 0.1);
                    text-align: center;
                    height: 30px;
                    color: #2C3E1F;
                    font-size: 13px;
                    font-weight: bold;
                }
                QProgressBar::chunk {
                    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                                      stop:0 #8B9456, stop:1 #9BAB5F);
                    border-radius: 6px;
                }
            """)
        self.progress.show()
        
        # Start compression in separate thread
        self.compression_thread = CompressionThread(self.selected_file)
        self.compression_thread.finished.connect(self.on_compression_finished)
        self.compression_thread.error.connect(self.on_compression_error)
        self.compression_thread.start()
    
    def on_compression_finished(self, dcmp_bytes, original_size, compressed_size, output_path):
        """Handle compression completion – save .dcmp file and update UI"""
        self.progress.close()
        
        try:
            with open(output_path, "wb") as fh:
                fh.write(dcmp_bytes)
            
            self.compressed_file = output_path
            
            # Calculate compression ratio
            ratio = (1 - compressed_size / original_size) * 100 if original_size else 0
            
            # Add to compressed files list in ViewCompressedFilesScreen
            file_info = {
                'original_name'   : os.path.basename(self.selected_file),
                'compressed_name' : os.path.basename(output_path),
                'file_path'       : output_path,
                'original_size'   : format_size(original_size),
                'compressed_size' : format_size(compressed_size),
                'ratio'           : ratio,
            }
            if hasattr(self.main_window, 'view_screen'):
                self.main_window.view_screen.add_compressed_file(file_info)
            
            # Display statistics
            stats_text = (
                f"✅ Compression Complete!\n\n"
                f"Original Size: {format_size(original_size)}\n"
                f"Compressed Size: {format_size(compressed_size)}\n"
                f"Compression Ratio: {ratio:.2f}% smaller\n\n"
                f"Saved as: {os.path.basename(output_path)}\n"
                f"Double-click the .dcmp file in File Explorer to auto-open it!"
            )
            self.stats_label.setText(stats_text)
            
            # Force text color using QPalette for visibility in dark mode
            stats_palette = self.stats_label.palette()
            if self.main_window and self.main_window.is_dark_mode:
                stats_palette.setColor(self.stats_label.foregroundRole(), QColor(232, 220, 200))
            else:
                stats_palette.setColor(self.stats_label.foregroundRole(), QColor(44, 62, 31))
            self.stats_label.setPalette(stats_palette)
            self.stats_label.show()
            
            # Show success message
            msg_box = QMessageBox(self)
            msg_box.setIcon(QMessageBox.Icon.Information)
            msg_box.setWindowTitle("Compression Successful")
            msg_box.setText(
                f"File compressed successfully!\n\n"
                f"Original: {format_size(original_size)}\n"
                f"Compressed: {format_size(compressed_size)}\n"
                f"Ratio: {ratio:.2f}% smaller\n\n"
                f"Output: {output_path}\n\n"
                f"💡 Tip: Double-click the .dcmp file in File Explorer to\n"
                f"automatically decompress and open the original file."
            )
            self._style_message_box(msg_box)
            msg_box.exec()
            
        except Exception as exc:
            msg_box = QMessageBox(self)
            msg_box.setIcon(QMessageBox.Icon.Critical)
            msg_box.setWindowTitle("Save Error")
            msg_box.setText(f"Failed to save compressed file:\n{str(exc)}")
            self._style_message_box(msg_box)
            msg_box.exec()
    
    def on_compression_error(self, error_msg):
        """Handle compression error"""
        self.progress.close()
        msg_box = QMessageBox(self)
        msg_box.setIcon(QMessageBox.Icon.Critical)
        msg_box.setWindowTitle("Compression Error")
        msg_box.setText(f"An error occurred during compression:\n{error_msg}")
        self._style_message_box(msg_box)
        msg_box.exec()


class MainMenuScreen(QWidget):
    """Main menu screen with logo at top and action buttons"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.main_window = parent
        self.init_ui()
    
    def init_ui(self):
        """Initialize main menu UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 30, 40, 40)
        layout.setSpacing(30)
        
        header_layout = QHBoxLayout()
        header_layout.setSpacing(15)
        
        self.header_logo = QLabel()
        self.header_logo.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        script_dir = os.path.dirname(os.path.abspath(__file__))
        logo_path = os.path.join(script_dir, "logo.png")
        if os.path.exists(logo_path):
            pixmap = QPixmap(logo_path)
            scaled_pixmap = pixmap.scaled(80, 80, 
                                          Qt.AspectRatioMode.KeepAspectRatio, 
                                          Qt.TransformationMode.SmoothTransformation)
            self.header_logo.setPixmap(scaled_pixmap)
        header_layout.addWidget(self.header_logo)
        
        self.app_name = QLabel("ZIPITUP")
        self.app_name.setStyleSheet("""
            QLabel {
                font-size: 36px;
                font-weight: bold;
                color: #8B9456;
                margin-left: 10px;
            }
        """)
        header_layout.addWidget(self.app_name)
        
        header_layout.addStretch()
        
        layout.addLayout(header_layout)
        
        self.separator = QFrame()
        self.separator.setFrameShape(QFrame.Shape.HLine)
        self.separator.setStyleSheet("background-color: #8B9456; max-height: 2px;")
        layout.addWidget(self.separator)
        
        layout.addSpacing(40)
        
        buttons_layout = QVBoxLayout()
        buttons_layout.setSpacing(20)
        buttons_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.compress_btn = self.create_menu_button("Compress File", "📦")
        self.view_btn     = self.create_menu_button("View Compressed Files", "📋")
        self.help_btn     = self.create_menu_button("Help / About", "ℹ️")
        self.exit_btn     = self.create_menu_button("Exit", "🚪")
        
        self.exit_btn.clicked.connect(lambda: self.main_window.quit_with_delay() if hasattr(self, 'main_window') and self.main_window else QApplication.instance().quit())
        
        buttons_layout.addWidget(self.compress_btn)
        buttons_layout.addWidget(self.view_btn)
        buttons_layout.addWidget(self.help_btn)
        buttons_layout.addWidget(self.exit_btn)
        
        layout.addLayout(buttons_layout)
        layout.addStretch()
    
    def create_menu_button(self, text, icon):
        """Create a styled menu button"""
        button = QPushButton(f"{icon}  {text}")
        button.setMinimumHeight(70)
        button.setMaximumWidth(500)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setStyleSheet("""
            QPushButton {
                background-color: #8B9456;
                color: #F5F5DC;
                border: none;
                border-radius: 10px;
                padding: 20px;
                font-size: 20px;
                font-weight: bold;
                text-align: left;
                padding-left: 30px;
            }
            QPushButton:hover {
                background-color: #9BAB5F;
            }
            QPushButton:pressed {
                background-color: #6B7446;
            }
        """)
        return button


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.is_dark_mode = False
        self.setup_sound()
        self.init_ui()
        # Check if launched with a .dcmp file argument (file-association auto-open)
        self._check_file_arg()
        # Silently ensure .dcmp is associated with this application on Windows.
        # Runs on a background thread so it never delays the UI.
        QTimer.singleShot(0, self._ensure_association_background)

    def _ensure_association_background(self):
        """
        Spin up a minimal QThread to call ensure_file_association() without
        blocking the main/UI thread.  Completely silent — no output, no dialogs.
        """
        class _AssocThread(QThread):
            def run(self):
                ensure_file_association()

        self._assoc_thread = _AssocThread()
        self._assoc_thread.start()
    
    def _check_file_arg(self):
        """
        If the application was launched by Windows file association
        (i.e. the user double-clicked a .dcmp file), sys.argv[1] will
        contain the path to that file.  We detect this here and trigger
        automatic decompression + open, bypassing the normal UI flow.
        """
        args = sys.argv[1:]
        if args and args[0].lower().endswith(DCMP_EXT):
            dcmp_path = args[0]
            # Wait for the event loop to start, then process the file
            QTimer.singleShot(200, lambda: self._auto_open_dcmp(dcmp_path))

    def _auto_open_dcmp(self, dcmp_path: str):
        """
        Called automatically when a .dcmp file is double-clicked.
        Decompresses in the background and opens the restored file.
        """
        if not os.path.isfile(dcmp_path):
            QMessageBox.critical(
                self, "File Not Found",
                f"Cannot find the compressed file:\n{dcmp_path}"
            )
            return

        # Show a non-blocking progress indicator
        self._auto_progress = QProgressDialog(
            f"Opening {os.path.basename(dcmp_path)} …", None, 0, 0, self
        )
        self._auto_progress.setWindowTitle("ZIPITUP – Auto-Opening")
        self._auto_progress.setWindowModality(Qt.WindowModality.ApplicationModal)
        self._auto_progress.setCancelButton(None)
        self._auto_progress.setMinimumDuration(0)
        self._auto_progress.show()

        self._auto_thread = DecompressionThread(dcmp_path)
        self._auto_thread.finished.connect(
            lambda data, csz, dsz, fname, ext: self._on_auto_decompress_done(
                data, csz, dsz, fname, ext, dcmp_path
            )
        )
        self._auto_thread.error.connect(self._on_auto_decompress_error)
        self._auto_thread.start()

    def _on_auto_decompress_done(self, data, compressed_size, decompressed_size,
                                  original_fname, original_ext, dcmp_path):
        """Write restored file to temp dir and open it with its default app."""
        import tempfile
        self._auto_progress.close()
        try:
            tmp_dir  = tempfile.mkdtemp(prefix="zipitup_")
            out_path = os.path.join(tmp_dir, original_fname)
            with open(out_path, "wb") as fh:
                fh.write(data)
            # Open the restored file with its default associated application
            import platform, subprocess
            system = platform.system()
            if system == "Windows":
                os.startfile(out_path)          # pylint: disable=no-member
            elif system == "Darwin":
                subprocess.Popen(["open", out_path])
            else:
                subprocess.Popen(["xdg-open", out_path])
        except Exception as exc:
            QMessageBox.critical(
                self, "Auto-Open Error",
                f"Could not restore and open the file:\n{exc}"
            )

    def _on_auto_decompress_error(self, error_msg):
        """Show error if auto-decompression fails."""
        self._auto_progress.close()
        QMessageBox.critical(
            self, "Decompression Error",
            f"Failed to decompress the file:\n\n{error_msg}"
        )

    def setup_sound(self):
        """Setup sound effect for button clicks"""
        try:
            sound_path = generate_click_sound()
            self.click_sound = QSoundEffect()
            self.click_sound.setSource(QUrl.fromLocalFile(sound_path))
            self.click_sound.setVolume(0.6)
            QTimer.singleShot(100, lambda: None)
        except:
            self.click_sound = None
    
    def play_click_sound(self):
        """Play button click sound"""
        try:
            if self.click_sound and self.click_sound.isLoaded():
                self.click_sound.play()
        except:
            pass
    
    def quit_with_delay(self):
        """Quit the application with a small delay to allow sound to play"""
        QTimer.singleShot(150, QApplication.instance().quit)
    
    def add_sound_to_button(self, button):
        """Add click sound to a button"""
        try:
            try:
                button.clicked.disconnect(self.play_click_sound)
            except:
                pass
            button.clicked.connect(self.play_click_sound)
        except:
            pass
    
    def add_sound_effects_to_all_buttons(self):
        """Add sound effects to all buttons in the application"""
        # Main menu buttons
        self.add_sound_to_button(self.main_menu.compress_btn)
        self.add_sound_to_button(self.main_menu.view_btn)
        self.add_sound_to_button(self.main_menu.help_btn)
        self.add_sound_to_button(self.main_menu.exit_btn)
        
        # Help and view screen back buttons
        self.add_sound_to_button(self.help_screen.back_btn)
        self.add_sound_to_button(self.view_screen.back_btn)
        
        # Compress screen buttons
        self.add_sound_to_button(self.compress_screen.back_btn)
        for btn in self.compress_screen.file_buttons:
            self.add_sound_to_button(btn)
        
        # File compression screens buttons
        for screen in self.file_compression_screens.values():
            self.add_sound_to_button(screen.select_btn)
            self.add_sound_to_button(screen.compress_btn)
            self.add_sound_to_button(screen.back_btn)
        
        # Theme toggle button
        self.add_sound_to_button(self.theme_toggle)
        
    def init_ui(self):
        """Initialize the user interface"""
        self.setWindowTitle("ZIPITUP - File Compressor")
        self.setMinimumSize(800, 650)
        self.setGeometry(100, 100, 1000, 800)
        
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        
        self.theme_toggle = ThemeToggleButton(self)
        self.theme_toggle.clicked.connect(self.toggle_theme)
        self.theme_toggle.move(self.width() - 100, 20)
        self.theme_toggle.raise_()
        
        self.stacked_widget = QStackedWidget()
        
        self.splash_screen = SplashScreen()
        self.stacked_widget.addWidget(self.splash_screen)
        
        self.main_menu = MainMenuScreen()
        self.stacked_widget.addWidget(self.main_menu)
        
        self.help_screen = HelpAboutScreen()
        self.stacked_widget.addWidget(self.help_screen)
        
        # Create view compressed files screen
        self.view_screen = ViewCompressedFilesScreen(self)
        self.stacked_widget.addWidget(self.view_screen)
        
        self.compress_screen = CompressFileScreen()
        self.stacked_widget.addWidget(self.compress_screen)
        
        self.file_compression_screens = {}
        file_types = ["DOCX", "CSV", "JSON", "XLSX", "BMP", "AVI", "PY", "MD"]
        for file_type in file_types:
            screen = FileCompressionScreen(file_type)
            screen.main_window = self  # Set reference to main window
            self.file_compression_screens[file_type] = screen
            self.stacked_widget.addWidget(screen)
            screen.back_btn.clicked.connect(self.show_compress_screen)
        
        for i, file_type in enumerate(file_types):
            self.compress_screen.file_buttons[i].clicked.connect(
                lambda checked, ft=file_type: self.show_file_compression_screen(ft)
            )
        
        self.main_menu.compress_btn.clicked.connect(self.show_compress_screen)
        self.main_menu.view_btn.clicked.connect(self.show_view_screen)
        self.main_menu.help_btn.clicked.connect(self.show_help_screen)
        self.help_screen.back_btn.clicked.connect(self.show_main_menu)
        self.view_screen.back_btn.clicked.connect(self.show_main_menu)
        self.compress_screen.back_btn.clicked.connect(self.show_main_menu)
        
        self.stacked_widget.setCurrentWidget(self.splash_screen)
        
        main_layout.addWidget(self.stacked_widget)
        
        self.apply_theme()
        
        # Add sound effects to all buttons after a short delay to ensure sound is loaded
        QTimer.singleShot(200, self.add_sound_effects_to_all_buttons)
        
        QTimer.singleShot(5000, self.show_main_menu)
    
    def show_main_menu(self):
        """Switch to main menu screen"""
        self.stacked_widget.setCurrentWidget(self.main_menu)
    
    def show_help_screen(self):
        """Switch to help/about screen"""
        self.stacked_widget.setCurrentWidget(self.help_screen)
    
    def show_view_screen(self):
        """Switch to view compressed files screen"""
        self.view_screen.refresh_file_list()
        self.stacked_widget.setCurrentWidget(self.view_screen)
    
    def show_compress_screen(self):
        """Switch to compress file screen"""
        self.stacked_widget.setCurrentWidget(self.compress_screen)
    
    def show_file_compression_screen(self, file_type):
        """Switch to specific file compression screen"""
        screen = self.file_compression_screens[file_type]
        # Reset the screen
        screen.selected_file      = None
        screen.compressed_file    = None
        screen.original_extension = None
        screen.file_label.setText("No file selected")
        
        # Apply theme-appropriate styling for reset state
        if self.is_dark_mode:
            screen.file_label.setStyleSheet("""
                QLabel {
                    font-size: 18px;
                    color: #E8DCC8;
                    padding: 15px;
                    background-color: rgba(139, 148, 86, 0.3);
                    border-radius: 8px;
                    min-width: 400px;
                    border: 2px solid #8B9456;
                }
            """)
        else:
            screen.file_label.setStyleSheet("""
                QLabel {
                    font-size: 18px;
                    color: #6B7446;
                    padding: 15px;
                    background-color: rgba(139, 148, 86, 0.15);
                    border-radius: 8px;
                    min-width: 400px;
                    border: 2px solid #8B9456;
                }
            """)
        screen.compress_btn.setEnabled(False)
        screen.stats_label.hide()
        self.stacked_widget.setCurrentWidget(screen)
    
    def resizeEvent(self, event):
        """Keep theme toggle in top-right corner"""
        super().resizeEvent(event)
        self.theme_toggle.move(self.width() - 100, 20)
        
    def toggle_theme(self):
        """Toggle between light and dark mode"""
        self.is_dark_mode = not self.is_dark_mode
        self.theme_toggle.is_dark_mode = self.is_dark_mode
        self.theme_toggle.update()
        self.apply_theme()
        
    def apply_theme(self):
        """Apply the current theme colors"""
        if self.is_dark_mode:
            self.setStyleSheet("""
                QMainWindow {
                    background-color: #1A1F14;
                }
                QWidget {
                    background-color: #1A1F14;
                    color: #E8DCC8;
                }
            """)
            
            self.splash_screen.logo_text.setStyleSheet("""
                QLabel {
                    font-size: 80px;
                    font-weight: bold;
                    color: #9BAB5F;
                    letter-spacing: 2px;
                    margin-top: 10px;
                }
            """)
            
            self.splash_screen.tagline.setStyleSheet("""
                QLabel {
                    font-size: 20px;
                    color: #B8B89F;
                    margin-top: 20px;
                }
            """)
            
            self.main_menu.app_name.setStyleSheet("""
                QLabel {
                    font-size: 36px;
                    font-weight: bold;
                    color: #9BAB5F;
                    margin-left: 10px;
                }
            """)
            
            self.main_menu.separator.setStyleSheet("background-color: #8B9456; max-height: 2px;")
            
            dark_button_style = """
                QPushButton {
                    background-color: #8B9456;
                    color: #F5F5DC;
                    border: none;
                    border-radius: 10px;
                    padding: 20px;
                    font-size: 20px;
                    font-weight: bold;
                    text-align: left;
                    padding-left: 30px;
                }
                QPushButton:hover {
                    background-color: #9BAB5F;
                }
                QPushButton:pressed {
                    background-color: #6B7446;
                }
            """
            
            self.main_menu.compress_btn.setStyleSheet(dark_button_style)
            self.main_menu.view_btn.setStyleSheet(dark_button_style)
            self.main_menu.help_btn.setStyleSheet(dark_button_style)
            self.main_menu.exit_btn.setStyleSheet(dark_button_style)
            
            self.help_screen.content_widget.setStyleSheet("background-color: #1A1F14;")
            
            self.help_screen.title.setStyleSheet("""
                QLabel {
                    font-size: 32px;
                    font-weight: bold;
                    color: #9BAB5F;
                    margin-left: 10px;
                }
            """)
            
            self.help_screen.separator.setStyleSheet("background-color: #8B9456; max-height: 2px;")
            
            section_title_style_dark = """
                QLabel {
                    font-size: 24px;
                    font-weight: bold;
                    color: #9BAB5F;
                }
            """
            self.help_screen.purpose_title.setStyleSheet(section_title_style_dark)
            self.help_screen.howto_title.setStyleSheet(section_title_style_dark)
            self.help_screen.dev_title.setStyleSheet(section_title_style_dark)
            
            self.help_screen.purpose_text.setStyleSheet("""
                QLabel {
                    font-size: 16px;
                    color: #E8DCC8;
                    padding: 10px 10px 20px 10px;
                }
            """)
            
            self.help_screen.howto_text.setStyleSheet("""
                QLabel {
                    font-size: 16px;
                    color: #E8DCC8;
                    padding: 10px 10px 20px 10px;
                }
            """)
            
            self.help_screen.dev_text.setStyleSheet("""
                QLabel {
                    font-size: 18px;
                    color: #E8DCC8;
                    padding: 10px 10px 30px 10px;
                    font-weight: 500;
                }
            """)
            
            self.help_screen.back_btn.setStyleSheet(dark_button_style)
            
            # Update view screen for dark mode
            self.view_screen.content_widget.setStyleSheet("background-color: #1A1F14;")
            
            self.view_screen.title.setStyleSheet("""
                QLabel {
                    font-size: 32px;
                    font-weight: bold;
                    color: #B8C882;
                    margin-left: 10px;
                }
            """)
            
            self.view_screen.separator.setStyleSheet("background-color: #A8B872; max-height: 2px;")
            self.view_screen.back_btn.setStyleSheet(dark_button_style)
            self.view_screen.refresh_file_list()
            
            self.compress_screen.app_name.setStyleSheet("""
                QLabel {
                    font-size: 36px;
                    font-weight: bold;
                    color: #9BAB5F;
                    margin-left: 10px;
                }
            """)
            
            self.compress_screen.separator.setStyleSheet("background-color: #8B9456; max-height: 2px;")
            
            self.compress_screen.title_label.setStyleSheet("""
                QLabel {
                    font-size: 28px;
                    font-weight: bold;
                    color: #9BAB5F;
                    margin: 20px 0;
                }
            """)
            
            dark_file_button_style = """
                QPushButton {
                    background-color: #8B9456;
                    color: #F5F5DC;
                    border: none;
                    border-radius: 10px;
                    padding: 20px 30px;
                    font-size: 24px;
                    font-weight: bold;
                    text-align: center;
                }
                QPushButton:hover {
                    background-color: #9BAB5F;
                }
                QPushButton:pressed {
                    background-color: #6B7446;
                }
            """
            
            for btn in self.compress_screen.file_buttons:
                btn.setStyleSheet(dark_file_button_style)
            
            self.compress_screen.back_btn.setStyleSheet(dark_button_style)
            
            for screen in self.file_compression_screens.values():
                screen.app_name.setStyleSheet("""
                    QLabel {
                        font-size: 36px;
                        font-weight: bold;
                        color: #9BAB5F;
                        margin-left: 10px;
                    }
                """)
                screen.separator.setStyleSheet("background-color: #8B9456; max-height: 2px;")
                screen.title_label.setStyleSheet("""
                    QLabel {
                        font-size: 32px;
                        font-weight: bold;
                        color: #9BAB5F;
                        margin-bottom: 20px;
                    }
                """)
                screen.file_label.setStyleSheet("""
                    QLabel {
                        font-size: 18px;
                        color: #E8DCC8;
                        padding: 15px;
                        background-color: rgba(139, 148, 86, 0.3);
                        border-radius: 8px;
                        min-width: 400px;
                        border: 2px solid #8B9456;
                    }
                """)
                screen.stats_label.setStyleSheet("""
                    QLabel {
                        font-size: 16px;
                        color: #E8DCC8;
                        padding: 15px;
                        background-color: rgba(139, 148, 86, 0.25);
                        border-radius: 8px;
                        min-width: 400px;
                        font-weight: 500;
                        border: 1px solid #8B9456;
                    }
                """)
                screen.select_btn.setStyleSheet(dark_button_style)
                screen.compress_btn.setStyleSheet("""
                    QPushButton {
                        background-color: #6B7446;
                        color: #F5F5DC;
                        border: none;
                        border-radius: 10px;
                        padding: 20px;
                        font-size: 22px;
                        font-weight: bold;
                    }
                    QPushButton:enabled {
                        background-color: #8B9456;
                    }
                    QPushButton:enabled:hover {
                        background-color: #9BAB5F;
                    }
                    QPushButton:enabled:pressed {
                        background-color: #6B7446;
                    }
                    QPushButton:disabled {
                        background-color: #3D3D3D;
                        color: #6B7446;
                    }
                """)
                screen.back_btn.setStyleSheet(dark_button_style)
            
        else:
            self.setStyleSheet("""
                QMainWindow {
                    background-color: #F5F5DC;
                }
                QWidget {
                    background-color: #F5F5DC;
                    color: #2C3E1F;
                }
            """)
            
            self.splash_screen.logo_text.setStyleSheet("""
                QLabel {
                    font-size: 80px;
                    font-weight: bold;
                    color: #8B9456;
                    letter-spacing: 2px;
                    margin-top: 10px;
                }
            """)
            
            self.splash_screen.tagline.setStyleSheet("""
                QLabel {
                    font-size: 20px;
                    color: #6B7446;
                    margin-top: 20px;
                }
            """)
            
            self.main_menu.app_name.setStyleSheet("""
                QLabel {
                    font-size: 36px;
                    font-weight: bold;
                    color: #8B9456;
                    margin-left: 10px;
                }
            """)
            
            self.main_menu.separator.setStyleSheet("background-color: #8B9456; max-height: 2px;")
            
            light_button_style = """
                QPushButton {
                    background-color: #8B9456;
                    color: #F5F5DC;
                    border: none;
                    border-radius: 10px;
                    padding: 20px;
                    font-size: 20px;
                    font-weight: bold;
                    text-align: left;
                    padding-left: 30px;
                }
                QPushButton:hover {
                    background-color: #9BAB5F;
                }
                QPushButton:pressed {
                    background-color: #6B7446;
                }
            """
            
            self.main_menu.compress_btn.setStyleSheet(light_button_style)
            self.main_menu.view_btn.setStyleSheet(light_button_style)
            self.main_menu.help_btn.setStyleSheet(light_button_style)
            self.main_menu.exit_btn.setStyleSheet(light_button_style)
            
            self.help_screen.content_widget.setStyleSheet("background-color: #F5F5DC;")
            
            self.help_screen.title.setStyleSheet("""
                QLabel {
                    font-size: 32px;
                    font-weight: bold;
                    color: #8B9456;
                    margin-left: 10px;
                }
            """)
            
            self.help_screen.separator.setStyleSheet("background-color: #8B9456; max-height: 2px;")
            
            section_title_style_light = """
                QLabel {
                    font-size: 24px;
                    font-weight: bold;
                    color: #8B9456;
                }
            """
            self.help_screen.purpose_title.setStyleSheet(section_title_style_light)
            self.help_screen.howto_title.setStyleSheet(section_title_style_light)
            self.help_screen.dev_title.setStyleSheet(section_title_style_light)
            
            self.help_screen.purpose_text.setStyleSheet("""
                QLabel {
                    font-size: 16px;
                    color: #2C3E1F;
                    padding: 10px 10px 20px 10px;
                }
            """)
            
            self.help_screen.howto_text.setStyleSheet("""
                QLabel {
                    font-size: 16px;
                    color: #2C3E1F;
                    padding: 10px 10px 20px 10px;
                }
            """)
            
            self.help_screen.dev_text.setStyleSheet("""
                QLabel {
                    font-size: 18px;
                    color: #2C3E1F;
                    padding: 10px 10px 30px 10px;
                    font-weight: 500;
                }
            """)
            
            self.help_screen.back_btn.setStyleSheet(light_button_style)
            
            # Update view screen for light mode
            self.view_screen.content_widget.setStyleSheet("background-color: #F5F5DC;")
            
            self.view_screen.title.setStyleSheet("""
                QLabel {
                    font-size: 32px;
                    font-weight: bold;
                    color: #8B9456;
                    margin-left: 10px;
                }
            """)
            
            self.view_screen.separator.setStyleSheet("background-color: #8B9456; max-height: 2px;")
            self.view_screen.back_btn.setStyleSheet(light_button_style)
            self.view_screen.refresh_file_list()
            
            self.compress_screen.app_name.setStyleSheet("""
                QLabel {
                    font-size: 36px;
                    font-weight: bold;
                    color: #8B9456;
                    margin-left: 10px;
                }
            """)
            
            self.compress_screen.separator.setStyleSheet("background-color: #8B9456; max-height: 2px;")
            
            self.compress_screen.title_label.setStyleSheet("""
                QLabel {
                    font-size: 28px;
                    font-weight: bold;
                    color: #8B9456;
                    margin: 20px 0;
                }
            """)
            
            light_file_button_style = """
                QPushButton {
                    background-color: #8B9456;
                    color: #F5F5DC;
                    border: none;
                    border-radius: 10px;
                    padding: 20px 30px;
                    font-size: 24px;
                    font-weight: bold;
                    text-align: center;
                }
                QPushButton:hover {
                    background-color: #9BAB5F;
                }
                QPushButton:pressed {
                    background-color: #6B7446;
                }
            """
            
            for btn in self.compress_screen.file_buttons:
                btn.setStyleSheet(light_file_button_style)
            
            self.compress_screen.back_btn.setStyleSheet(light_button_style)
            
            for screen in self.file_compression_screens.values():
                screen.app_name.setStyleSheet("""
                    QLabel {
                        font-size: 36px;
                        font-weight: bold;
                        color: #8B9456;
                        margin-left: 10px;
                    }
                """)
                screen.separator.setStyleSheet("background-color: #8B9456; max-height: 2px;")
                screen.title_label.setStyleSheet("""
                    QLabel {
                        font-size: 32px;
                        font-weight: bold;
                        color: #8B9456;
                        margin-bottom: 20px;
                    }
                """)
                screen.file_label.setStyleSheet("""
                    QLabel {
                        font-size: 18px;
                        color: #6B7446;
                        padding: 15px;
                        background-color: rgba(139, 148, 86, 0.15);
                        border-radius: 8px;
                        min-width: 400px;
                        border: 2px solid #8B9456;
                    }
                """)
                screen.stats_label.setStyleSheet("""
                    QLabel {
                        font-size: 16px;
                        color: #2C3E1F;
                        padding: 15px;
                        background-color: rgba(139, 148, 86, 0.2);
                        border-radius: 8px;
                        min-width: 400px;
                        font-weight: 500;
                        border: 1px solid #8B9456;
                    }
                """)
                screen.select_btn.setStyleSheet(light_button_style)
                screen.compress_btn.setStyleSheet("""
                    QPushButton {
                        background-color: #6B7446;
                        color: #F5F5DC;
                        border: none;
                        border-radius: 10px;
                        padding: 20px;
                        font-size: 22px;
                        font-weight: bold;
                    }
                    QPushButton:enabled {
                        background-color: #8B9456;
                    }
                    QPushButton:enabled:hover {
                        background-color: #9BAB5F;
                    }
                    QPushButton:enabled:pressed {
                        background-color: #6B7446;
                    }
                    QPushButton:disabled {
                        background-color: #A9A9A9;
                        color: #D3D3D3;
                    }
                """)
                screen.back_btn.setStyleSheet(light_button_style)


def main():
    app = QApplication(sys.argv)
    
    font = app.font()
    font.setFamily("Segoe UI")
    app.setFont(font)
    
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
