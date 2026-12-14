# Video Studio (n8n)

Upload a finished video and download an upload pack:
- 3 titles, description, tags, pinned comment
- Promise check: does the video deliver what the title says?
- Predicted drop-off points, with fixes
- `edit-notes.srt`: drag into Premiere Pro to see each fix on the timeline (delete that caption track before exporting)
- Facts to verify and Shorts ideas

## Setup
1. Get a Gemini API key at https://aistudio.google.com
2. In n8n, import `studio.json`.
3. In **Send video**, create a **Header Auth** credential: Name `x-goog-api-key`, Value your key. Select it in **Check file** and **Ask Gemini**.
4. Click **Execute workflow** and upload a short test video.

## Know before use
- Free tier limits apply, and Google may use free-tier data to improve its products.
- n8n limits upload size. Start with a small export (720p, a few minutes).
- Predictions are AI opinions, not YouTube data. Check facts yourself.
- Upload and schedule in YouTube Studio. This workflow does not publish.
