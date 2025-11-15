# Frontend - Voice Booking UI

A simple push-to-talk web interface for the Voice Booking system.

## Features

- **Push-to-Talk**: Press and hold the microphone button to record audio
- **Real-time Feedback**: Visual indicators for recording, processing, and playback states
- **Session Management**: Generate or use custom session IDs
- **Conversation History**: View past interactions in the current session
- **Responsive Design**: Works on desktop and mobile devices

## Quick Start

1. **Ensure backend is running**
   ```bash
   cd ../backend
   docker compose up -d
   ```

2. **Serve the frontend**
   
   Using Python (recommended):
   ```bash
   cd frontend
   python -m http.server 3000
   ```
   
   Or using Node.js:
   ```bash
   npx serve -p 3000
   ```
   
   Or any other static file server.

3. **Open in browser**
   ```
   http://localhost:3000
   ```

## Usage

1. **Start a Session**: The app generates a session ID automatically, or you can enter your own
2. **Record Audio**: Press and hold the microphone button while speaking
3. **Release to Send**: Release the button to send your audio to the backend
4. **Listen to Response**: The system will transcribe your speech, process it, and play back the audio response
5. **View History**: See your conversation history at the bottom of the page

### Session Duration

- **Session Lifetime**: 1 hour (3600 seconds) from last activity
- **Session State**: Stored in Redis with automatic expiration
- **Continuing Conversations**: Use the same session ID within 1 hour to continue a conversation
- **New Session**: After 1 hour of inactivity, the session expires and you'll need to start fresh

## Configuration

Edit `app.js` to change the backend URL:

```javascript
const API_BASE_URL = 'http://localhost:8000';
```

## Browser Requirements

- Modern browser with Web Audio API support (Chrome, Firefox, Safari, Edge)
- Microphone access permission
- HTTPS or localhost (required for microphone access)

## Troubleshooting

### Microphone Access Denied
- Check browser permissions for microphone access
- Ensure you're accessing via HTTPS or localhost
- Try a different browser

### CORS Errors
- Ensure the backend is configured to allow CORS from your frontend origin
- Check that the backend is running on the expected port (8000)

### Audio Not Playing
- Check browser console for errors
- Ensure your browser supports Web Audio API
- Try refreshing the page

### Backend Connection Failed
- Verify backend is running: `curl http://localhost:8000/health`
- Check the API_BASE_URL in app.js matches your backend URL
- Ensure no firewall is blocking the connection

## Architecture

### File Structure
```
frontend/
├── index.html       # Main HTML structure
├── style.css        # Styling and animations
├── app.js           # Application logic and API integration
├── README.md        # This file
└── QUICKSTART.md    # Quick setup guide
```

### Data Flow
```
User Interface (Browser)
    ↓
[Press & Hold Button]
    ↓
MediaRecorder API → Capture Audio
    ↓
[Release Button]
    ↓
FormData → POST /chat/audio
    ↓
Backend Processing:
  - Deepgram ASR (Speech → Text)
  - BookingService (Process Request)
  - Deepgram TTS (Text → Speech)
    ↓
Streaming Audio Response
    ↓
Web Audio API → Play Audio
    ↓
Update UI (Transcript + History)
```

## API Integration

The frontend integrates with the backend `/chat/audio` endpoint:

- **Request**: Multipart form data with audio file and session_id
- **Response**: Streaming audio/wav with headers containing transcript and reply text
- **Headers Used**:
  - `X-Transcript`: Your transcribed speech
  - `X-Reply-Text`: System's text response
  - `X-Trace-Id`: Request trace ID for debugging

## Development

The frontend is vanilla JavaScript with no build step required. Simply edit the files and refresh your browser.

### File Structure

- **index.html**: Page structure and layout
- **style.css**: All styling including responsive design and animations
- **app.js**: Core functionality:
  - MediaRecorder API for audio capture
  - Fetch API for backend communication
  - Web Audio API for playback
  - Session and history management
