// generated from timeline.json by build.mjs
export const TL      = {
 "meta": {
  "w": 1080,
  "h": 1920,
  "fps": 30,
  "dur": 11.933,
  "clock": "reads",
  "register": "handmade",
  "loop": false,
  "grid": "none",
  "music_prefaded": false
 },
 "objects": [
  {
   "id": "paper",
   "role": "constant",
   "what": "warm paper ground and the ink line"
  },
  {
   "id": "notes",
   "role": "hero",
   "what": "her notes in blue ink"
  }
 ],
 "scenes": [
  {
   "id": "locker",
   "builder": "locker",
   "start": 0.0,
   "beats": {},
   "transitionOut": {
    "type": "cut",
    "dur": 0.0,
    "why": "scene 1"
   },
   "end": 4.267
  },
  {
   "id": "note",
   "builder": "note",
   "start": 4.267,
   "beats": {},
   "transitionOut": {
    "type": "cut",
    "dur": 0.0,
    "why": "scene 2"
   },
   "end": 8.4
  },
  {
   "id": "classroom",
   "builder": "classroom",
   "start": 8.4,
   "beats": {},
   "end": 11.933
  }
 ],
 "cuts": [],
 "hero": null,
 "silences": [],
 "dips": [],
 "sfx_cues": [],
 "voice": [
  {
   "at": 0.0,
   "file": "/tmp/vtest/voice/001.wav",
   "line": "t1"
  },
  {
   "at": 4.28,
   "file": "/tmp/vtest/voice/002.wav",
   "line": "t2"
  },
  {
   "at": 8.396,
   "file": "/tmp/vtest/voice/003.wav",
   "line": "t3"
  }
 ],
 "texts": [
  {
   "id": "t1",
   "text": "This is the first line of the story.",
   "arrive": 0.0,
   "from": 0.567,
   "to": 3.967,
   "px": 96,
   "role": "hook"
  },
  {
   "id": "t2",
   "text": "Then something happens on the page.",
   "arrive": 4.267,
   "from": 4.767,
   "to": 8.1,
   "px": 72
  },
  {
   "id": "t3",
   "text": "Follow for more stories.",
   "arrive": 8.4,
   "from": 8.833,
   "to": 11.633,
   "px": 72
  }
 ],
 "terms": [
  "note",
  "day"
 ],
 "phone": [],
 "title": "Test Story",
 "cover": "A short test story."
};
