# Essay Writer V19 for macOS

Keep these files together. Install Python 3.10 or later with Tkinter if it is missing. The macOS installer from [python.org](https://www.python.org/downloads/macos/) includes Tkinter. Microsoft Word is optional for this edition.

## Install and open

In Terminal, type `bash ` (with a trailing space), drag **Open_Essay_Writer.command** into the Terminal window, and press Return. The first run installs the Python packages in a private environment. Later runs reuse that environment and launch the app. The first run needs internet access.

To enable Finder launches, run `chmod +x Open_Essay_Writer.command` from this folder. Then double-click the launcher. Files copied from Windows may need this step.

## Use the Mac edition

Import a DOCX or paste your text, enter the essay title, then choose **Preview** or **Save complete Word file**. Preview opens in your default DOCX app. **Save draft** stores the editor text locally. Export supports formatted paragraphs, links, and editable Word tables. Saved DOCX files open in Word for Mac and other DOCX editors.

For works by the same author in the same year, enter the same suffix in the citation and reference, as in `Lee (2026a)`, `(Lee, 2026b)` and `Lee, A. (2026b). Second study.` Preview, export and Part 2 preserve one or two letters exactly as entered, including `2026B` and `2026aa`. No setting is needed.

Choose **Skip title page** at the date prompt or clear **Include title page** on **Essay** or **Title Page** to put the essay title and text on page one. The name you enter still sets the document author. The title page is on by default. Remembering formatting settings keeps your choice and skips the date prompt when the title page is off.

To extend a finished paper, choose **Add to existing paper** on **Essay**. Use the Essay box or another DOCX as the new section, then select the finished paper. The app updates the original paper in place and keeps its creation date. Part 2 goes before a standalone **References** heading, or at the end if there is none. To replace the old bibliography, include **References** on its own line and paste the complete list underneath in the order you want. Including only new prose keeps the original list.

The **Add to existing paper** menu also offers **Draft Part 2 in sittings**, **Resume Part 2 sitting** and **Finish remaining Part 2**. In sitting mode the progress bar shows the sitting number and its word count. The continuous options finish the remaining checkpoints automatically. macOS writes each checkpoint with the offline writer. A complete replacement bibliography is saved after the prose.

The Windows edition is required for live typing in Word, Draft in Sittings, live session recovery, and Word Experiment. Those features use Windows Word automation. The Mac edition uses the offline DOCX writer and installs no Windows dependencies. Diagnostics scans saved DOCX files.

The Mac edition keeps its settings and editor recovery in `~/Library/Application Support/Essay Writer V19`. Keep that folder if you want to retain your saved drafts and preferences.
