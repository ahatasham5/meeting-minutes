# মিটিং মিনিটস সিস্টেম

এটি একটি FastAPI + Next.js অ্যাপ। এখানে মিটিং অডিও আপলোড করলে সিস্টেম স্পিকার আলাদা করার চেষ্টা করবে, ট্রান্সক্রিপ্ট তৈরি করবে, তারপর স্পিকারভিত্তিক সারাংশ, সিদ্ধান্ত, অ্যাকশন আইটেম এবং ফলো-আপসহ মিটিং মিনিটস বানাবে।

## এক ক্লিকে চালু করুন

Windows-এ প্রজেক্ট চালাতে রুট ফোল্ডারের এই ফাইলটিতে ডাবল-ক্লিক করুন:

```text
start-app-windows.bat
```

এই ফাইলটি নিজে নিজে:

- `backend\.env` না থাকলে তৈরি করবে
- `backend\.venv` না থাকলে Python virtual environment তৈরি করবে
- backend dependency install করবে
- `frontend\node_modules` না থাকলে `npm install` চালাবে
- FastAPI backend চালু করবে: `http://127.0.0.1:8000`
- Next.js frontend চালু করবে: `http://127.0.0.1:3000`
- ব্রাউজারে অ্যাপ খুলে দেবে

অ্যাপ ব্যবহার করার সময় Backend এবং Frontend নামে যে দুটি command window খুলবে, সেগুলো খোলা রাখতে হবে। অ্যাপ বন্ধ করতে চাইলে ওই দুটি window বন্ধ করুন।

## প্রয়োজনীয় সফটওয়্যার

এক-ক্লিক launcher চালানোর আগে এগুলো থাকা দরকার:

- Python 3.11 বা নতুন ভার্সন
- Node.js LTS
- npm

এই মেশিনে Python সাধারণত এখানে পাওয়া যায়:

```text
C:\Users\AhatashamArman\AppData\Local\Programs\Python\Python311\python.exe
```

launcher এই path-টিও খুঁজে দেখে, তাই PowerShell-এ `python` command কাজ না করলেও অ্যাপ চালু হতে পারে।

## API Key ব্যবহার

Frontend-এ API key input box আছে। আপনি সরাসরি UI-তে API key দিতে পারেন।

চাইলে `backend\.env` ফাইলেও key রাখতে পারেন:

```env
OPENAI_API_KEY=
GEMINI_API_KEY=
```

যদি UI-তে key দেন, সেটি request-এর সঙ্গে backend-এ যাবে। যদি UI-তে key না দেন, backend `.env` থেকে key নেওয়ার চেষ্টা করবে।

## মডেল সিলেকশন

অ্যাপে `Load latest models` বাটন আছে। এটি আপনার দেওয়া provider এবং API key দিয়ে provider-এর model list endpoint থেকে মডেল লোড করে।

সাপোর্ট করা provider:

- OpenAI
- Google Gemini

Upload mode-এ diarization/transcription model এবং minutes generation model নির্বাচন করা যায়।

Live mode-এ Google Live API model নির্বাচন করা যায়। Live session শেষে collected transcript segment থেকে minutes তৈরি করা যায়।

## কীভাবে ব্যবহার করবেন

1. `start-app-windows.bat` ডাবল-ক্লিক করুন।
2. ব্রাউজারে `http://127.0.0.1:3000` খুলবে।
3. Provider নির্বাচন করুন: OpenAI বা Google Gemini।
4. API key দিন।
5. `Load latest models` চাপুন।
6. Upload mode হলে audio/video file নির্বাচন করুন।
7. diarization/transcription model এবং minutes model নির্বাচন করুন।
8. `Prepare minutes` চাপুন।
9. Transcript এবং Meeting Minutes ডান পাশে দেখা যাবে।

## Backend API

FastAPI backend endpoint:

- `GET /health`  
  backend চালু আছে কিনা পরীক্ষা করে।

- `POST /api/models`  
  OpenAI বা Google থেকে latest available model list আনে।

- `POST /api/meeting-minutes`  
  audio upload নিয়ে transcript, diarization segment এবং meeting minutes তৈরি করে।

- `WS /api/live/google`  
  Google Live API session proxy করে।

- `POST /api/live/finalize`  
  live transcript segment থেকে final meeting minutes তৈরি করে।

## Project Structure

```text
backend/
  app/
    main.py
    providers/
    services/
  requirements.txt
  .env.example

frontend/
  app/
    page.tsx
    globals.css
  package.json

start-app-windows.bat
README.md
```

## Manual Backend Run

যদি manually backend চালাতে চান:

```powershell
cd "C:\Madara\Quick APP\meeting minuts\backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

প্রথমবার dependency install করতে:

```powershell
cd "C:\Madara\Quick APP\meeting minuts"
C:\Users\AhatashamArman\AppData\Local\Programs\Python\Python311\python.exe -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

## Manual Frontend Run

```powershell
cd "C:\Madara\Quick APP\meeting minuts\frontend"
npm.cmd install
npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
```

## গুরুত্বপূর্ণ নোট

- OpenAI diarization model আপনার account-এ available হলে dropdown-এ দেখা যাবে।
- Google uploaded audio flow Gemini `generateContent` এবং Files API ব্যবহার করে।
- Google Live API live session-এর জন্য। নির্ভরযোগ্য multi-speaker meeting diarization দরকার হলে recorded upload flow ব্যবহার করা ভালো।
- অ্যাপে local upload size limit রাখা হয়নি। তবে OpenAI/Google provider-side limit বা timeout থাকলে provider request reject করতে পারে।
- বড় audio file হলে processing সময় বেশি লাগতে পারে।
- `backend\.env` ফাইলে secret key রাখলে সেটি Git-এ commit করবেন না। `.gitignore`-এ `.env` ignore করা আছে।

## Troubleshooting

যদি frontend না খোলে:

```text
http://127.0.0.1:3000
```

যদি backend check করতে চান:

```text
http://127.0.0.1:8000/health
```

যদি port already running দেখায়, আগে খোলা Backend/Frontend command window বন্ধ করুন, তারপর আবার `start-app-windows.bat` চালান।

যদি dependency install আটকে যায়, internet connection পরীক্ষা করুন।
# meeting-minutes
