# Chrome procedure

Use browser controls available in the current agent. The extension is
installed in the user's Chrome profile. A clean automation profile may
lack the extension or Juicer session. If access is blocked, identify the
missing permission for the host app (for example GoLand when launched
from its terminal). On macOS, Chrome Apple Events can open and verify
tabs. System Events or Accessibility can operate the page and file picker.
Read back visible text, roles and labels after each change. The positions
and element indices change as the page loads.

## Extract the original audio

- Verify the regular watch page's video ID, title and full duration.
  Under the player find the music note **MP3 Converter** (MP3 Конвертер)
  in the primary downloader actions (`.ytdl-primary-actions`). If icon
  buttons have no accessible label, inspect their tooltips or active panel
  and verify `.mp3-converter` with **Выберите битрейт MP3**. The blue
  Tubly download button and the extension toolbar popup are separate controls.
- Select 128 kbps and the original audio matching the input language, e.g.
  **English (US) original**. Avoid dubbed tracks. Verify start 00:00 and
  end at full duration. Disable player sync if it changes the range.
- Capture the current download list. Click **Загрузить** inside the
  converter once. Progress can restart for audio processing. Wait for
  Chrome's completed download and match the new entry to the title and
  start time. Check the actual filename including any Chrome suffix.
  Never select an older file by title or the newest arbitrary MP3.
- Wait until the file size is stable and nonzero and the download has
  finished. Inspect the audio and compare its duration with the player
  (allow about one second for rounding).

```sh
ffprobe -v error -select_streams a:0 -show_entries stream=codec_name,bit_rate:format=duration -of json "$mp3"
```

- Require an MP3 audio stream. Move that exact new file to
  `downloads/VIDEO_ID.mp3` under the history root without overwriting
  existing files. On resume verify an existing file against the session
  before reuse. Keep track of the exact owned path for cleanup.

## Create the draft

Open `https://juicer-admin.internal.lingogochi.com/harvesting/new`.
Fill **Name** with the copied title and **Video URL (reference link)**
with the canonical Shorts URL. Select **Upload video**. The **Video file
(MP4)** picker filters out MP3 by default. On macOS use **Показать
параметры → Формат → Все файлы**. Use Cmd+Shift+G, enter the absolute
path, select the matching result, confirm and click **Открыть**.
Alternatively use a browser file-input tool on that same control.
Verify the filename shown in the form. Keep the actual MP3 extension.

Fill original and translation language codes and select exactly the
validated author and any manually supplied topics and genre. If no genre
was supplied, select it during automatic categorization before JSON import.
Verify exactly one required genre in the saved draft before publishing. Read back all fields and selection counts.
Click **Create draft** once. Wait through **Creating…** while Juicer
processes the upload. A file shown in the picker only confirms local
selection. As soon as Chrome navigates to
`/harvesting/ID`, save the draft checkpoint before checking metadata and
the Phase 2 transcript. On timeout check Harvest Drafts before retrying.
