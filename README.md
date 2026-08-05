# ZIPITUP – File Compressor

![ZIPITUP Landing Page](screenshots/splash_screen.png)

A desktop file compression application built using Python, PyQt6, and Object-Oriented Programming (OOP) principles. ZIPITUP implements a custom compression engine from scratch, applying core Data Structures and Algorithms (DSA) concepts — including hash tables, LZ77 sliding-window matching, and Huffman coding — with no reliance on zlib, gzip, or any third-party library for the actual encoding. It wraps this engine in a polished desktop GUI for compressing and restoring files of virtually any type.

## Overview:

ZIPITUP streamlines file compression by letting users select any file, compress it into a lightweight custom `.dcmp` container, and restore it later with a guaranteed byte-for-byte match to the original. Unlike compressors limited to a single format, ZIPITUP's engine operates on raw bytes, so it works across documents, spreadsheets, images, videos, source code, and more.

## Features:

### Compression Engine:

* Custom-built compression algorithm (LZ77 + Huffman coding) — no `zlib`/`gzip` used for encoding
* Format-agnostic: compresses DOCX, CSV, JSON, XLSX, BMP, AVI, PY, MD, and other file types
* Self-describing `.dcmp` container format storing filename, extension, size, and checksum
* CRC32 integrity verification on every decompression
* Lossless, byte-for-byte file restoration

### Application Features:

* Compress and decompress files through a simple, guided interface
* Live compression statistics (original size, compressed size, ratio saved)
* Compressed file history panel for the current session
* One-click restore: double-clicking a `.dcmp` file (Windows) auto-decompresses and opens it
* Automatic, silent Windows file-association registration on first run
* Background-threaded compression/decompression (UI never freezes)
* Light/dark theme toggle with a custom animated switch
* Splash screen and UI sound feedback

## Technology Stack:

| Category      | Technologies                                          |
| -------------- | ------------------------------------------------------ |
| Language        | Python 3                                               |
| GUI Framework   | PyQt6 (Widgets, Core, Gui, Multimedia)                 |
| Architecture    | Object-Oriented Programming (OOP), multithreading (`QThread` + `pyqtSignal`) |
| Algorithms      | LZ77 sliding-window matching, canonical fixed Huffman coding |
| Data Structures | Hash-table match finder, custom bit reader/writer, symbol/code lookup tables |
| Integrity       | CRC32 checksums, custom binary header format (`struct`) |
| System          | Windows Registry (`winreg`) file association, `subprocess`/`os.startfile` |

## Application Screenshots:

<details>
  <summary><b>Click to View Screenshots</b></summary>

  <br>

### splash_screen

![splash_screen](screenshots/splash_screen.png)

### Main Menu

![Main Menu](screenshots/main_menu.png)

### File Type Selection

![File Type Selection](screenshots/file_type_selection.png)

### Compression Results

![Compression Results](screenshots/compression_results.png)


### Dark Mode

![Dark Mode](screenshots/dark_mode.png)

### Help & About

![Help and About](screenshots/help_about.png)

</details>

## Compression Algorithm:

ZIPITUP implements a simplified, single-block variant of **DEFLATE** (RFC 1951), written entirely from scratch:

1. **LZ77** – A hash-indexed sliding window (32 KB back, 258-byte max match) finds repeated byte sequences and replaces them with `(length, distance)` back-references instead of storing the bytes again.
2. **Fixed Huffman Coding** – The resulting token stream is entropy-coded using DEFLATE's canonical fixed Huffman tables, packed bit-by-bit through a custom `BitWriter`.
3. **`.dcmp` Container** – The compressed bitstream is wrapped with the original filename, extension, size, and a CRC32 checksum, so decompression can perfectly reconstruct and verify the original file.

```text
Original File → LZ77 Match Finder → Token Stream → Huffman Encoder → .dcmp Container
```

## Installation & Setup:

### 1. Clone the Repository

```bash
git clone https://github.com/<your-username>/zipitup.git
cd zipitup
```

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

Activate the virtual environment:

**Windows**

```bash
venv\Scripts\activate
```

**macOS / Linux**

```bash
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install PyQt6 PyQt6-Qt6 PyQt6-multimedia
```

### 4. Run the Application

```bash
python Frontend.py
```

## Usage:

1. Launch the app and select **Compress a File** from the main menu.
2. Choose a file type category and browse to your file.
3. Click **Compress** — statistics for original size, compressed size, and ratio saved are displayed once complete.
4. To restore a file, double-click the `.dcmp` file in File Explorer (Windows) or use **Decompress a File** in the app.
5. Check **View Compressed Files** to review everything compressed in the current session.

## Project Structure:

```text
ZIPITUP/
│
├── Backend.py          # Compression engine: LZ77, Huffman coding, .dcmp format, file association
├── Frontend.py          # PyQt6 GUI: screens, threads, theming, sound feedback
├── logo.png              # Application logo
├── click_sound.wav       # UI interaction sound effect
├── screenshots/          # Application screenshots
└── README.md
```

## Key Highlights:

* Built a fully original DEFLATE-style compression engine from scratch — not a wrapper around `zlib`/`gzip`.
* Designed a self-contained custom binary format (`.dcmp`) capable of round-tripping any file type.
* Implemented automatic, silent Windows file-association registration with no installer required.
* Kept the UI responsive under load by running all compression/decompression on background threads.
* Applied OOP principles throughout, separating the compression engine (`Backend.py`) from the presentation layer (`Frontend.py`).

## Future Enhancements:

* Dynamic Huffman trees for better compression ratios on small or repetitive files
* Batch compression/decompression of multiple files at once
* Cross-platform file association (macOS `.plist` / Linux MIME types)
* Benchmarking against standard `zlib`/`gzip`
* Persistent compression history across sessions
* Drag-and-drop file support

## Contributors:

* **Javeria Iftikhar**
* **Zerwa Ilyas**
* **Hiba Khan**
* **Shanzeh zaman**

## Author:

**Javeria Iftikhar**

Computer System Student • Python Developer • Algorithms & Backend Enthusiast
