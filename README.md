[README.md](https://github.com/user-attachments/files/35841059/README.md)
# Brewfather® Backup Recipe and Batch Reader & Printer

A local Windows 11 web viewer and printable brew sheet tool for streaming, searching, viewing, and printing recipes and batches from a Brewfather backup.json file.

I backup my whole Brewfather data every month - just in case. But it struck me that it would be handy to be able to interrogate the backup.json offline if there was some disruption to Brewfather operations. I use Brewfather for all my recipe development, you can check out my books here  https://prstemp.wixsite.com/tritun-books

## Installation & Running on Windows 11 and Chrome
Install Python 3.10 or newer and ensure Add Python to PATH is checked.

## Downloading

The easiest way to download with **No Git required:** Click the green **Code** button on this repository page and select **Download ZIP**. Extract the ZIP archive, open the extracted folder, and single-click `start_app.bat`.
 
On the first run, it creates .venv and installs fastapi, uvicorn, ijson, and jinja2.
It starts a local server on http://127.0.0.1:8000 and launches the app in a standalone browser window with a copper mug icon. Like this -

<img width="2175" height="512" alt="Blank Screen" src="https://github.com/user-attachments/assets/e31cc6ac-118b-4a4b-b208-b83c29de93e3" />

To stop the app, close the browser window and press Ctrl + C (or close) the Brewfather Server console window. 

## Importing & Re-indexing
In Brewfather>Settings>Data>Export Backup,   Click Export (Note that this is only available once per day)
In File Explorer, hold Shift, right-click your backup.json file, and click Copy as path.
Paste the path into the top bar and click Import / Re-index.

Large backup files are streamed incrementally with ijson and stored in brewfather.db for fast searching. 

Note Re-importing a newer backup updates existing entries and adds new ones. You can also upload individually downloaded Brewfather® Recipe or Batch JSON files although this is not its primary purpose. 

## Brew Sheet Features
Search recipes and batches by name, batch number, style, ingredients, or notes, with batch status filtering e.g. Fermenting, Conditioning etc.
[I have found that it is useful to change the default name Batch in Batch Planning to something more meaningful!]
Switch between Metric (L, kg/g, °C, EBC via SRM × 1.97) and Imperial (gal, lb/oz, °F, SRM).

Example Recipe
<img width="2173" height="909" alt="Example_Recipe" src="https://github.com/user-attachments/assets/28537de2-f68c-434d-8d3a-71f8fd432aef" />
Example Batch
<img width="2162" height="933" alt="Example_Batch" src="https://github.com/user-attachments/assets/d64f5860-f6d7-4eeb-959e-1f47b5a1c64b" />

Displays masses under 1 kg in grams in Metric mode, DD-MM-YYYY dates, centered top vitals boxes, SO₄/Cl water ratio, 
Measurements before Status History, Miscellaneous & Water Agents and Batch Recipe.

Dedicated Print and Save as PDF buttons using @media print styling.

## Attribution and Disclaimer

This is an unofficial local reader and printable brew sheet tool for viewing Brewfather® backup.json exports.
It is not affiliated with, endorsed by, or maintained by Brewfather®.

Built with Python, FastAPI, Uvicorn, ijson, Jinja2, and SQLite. Developed with assistance from Gemini (the python, html, and bat bits). 
Specification, prompting, debugging and testing by me on Windows 11 and Chrome.	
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
	
