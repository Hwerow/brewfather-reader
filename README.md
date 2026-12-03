[README.md](https://github.com/user-attachments/files/35841059/README.md)
# Brewfather Backup Reader & Printer

A local Windows 11 web viewer and printable brew sheet tool for streaming, searching, viewing, and printing recipes and batches from a Brewfather `Backup.json` file (as well as individual exported recipe/batch JSON files).

## Folder Structure

```text
C:\BrewfatherReader\
├── app.py
├── requirements.txt
├── start_app.bat
├── brewfather.db          # Created automatically on first import
├── .venv\                 # Created automatically on first run
├── static\
│   └── copper-mug.svg
└── templates\
    └── index.html
	
	
Installation & Running on Windows 11
Install Python 3.10 or newer and ensure Add Python to PATH is checked.

Place the project files in a folder such as C:\BrewfatherReader\.

Double-click start_app.bat.

On the first run, it creates .venv and installs fastapi, uvicorn, ijson, and jinja2.

It starts the local server on http://127.0.0.1:8000 and launches the app in a standalone browser window with a copper mug icon.

To stop the app, close the browser window and press Ctrl + C (or close) the Brewfather Server console window.

Importing & Re-indexing
In File Explorer, hold Shift, right-click your Backup.json file (or an individual exported recipe/batch .json), and click Copy as path.

Paste the path into the top bar and click Import / Re-index.

Large backup files are streamed incrementally with ijson and stored in brewfather.db for fast searching. Re-importing a newer backup updates existing entries and adds new ones.

Brew Sheet Features
Search recipes and batches by name, batch number, style, ingredients, or notes, with batch status filtering.

Switch between Metric (L, kg/g, °C, EBC via SRM × 1.97) and Imperial (gal, lb/oz, °F, SRM).

Displays masses under 1 kg in grams in Metric mode, DD-MM-YYYY dates, centered top vitals boxes, SO₄/Cl water ratio, Measurements before Status History, and print page breaks before Miscellaneous & Water Agents and Batch Recipe.

Dedicated Print and Save as PDF buttons using @media print styling.

Attribution & Disclaimer
This is an unofficial local reader and printable brew sheet tool for viewing Brewfather Backup.json exports. It is not affiliated with, endorsed by, or maintained by Brewfather.

Built with Python, FastAPI, Uvicorn, ijson, Jinja2, and SQLite. Developed with assistance from Gemini and customized/tested on Windows 11.	
