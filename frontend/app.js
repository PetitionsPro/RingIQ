// Configuration
const API_BASE_URL = 'http://localhost:8000';
const AUDIO_ENDPOINT = `${API_BASE_URL}/chat/audio`;
const FIXED_USER_ID = '22222222-2222-2222-2222-222222222222'; // MVP fixed user ID

// State
let mediaRecorder = null;
let audioChunks = [];
let isRecording = false;
let sessionId = '';
let audioContext = null;
let currentAudioSource = null;

// DOM Elements
const recordButton = document.getElementById('recordButton');
const statusDiv = document.getElementById('status');
const sessionIdInput = document.getElementById('sessionId');
const generateSessionBtn = document.getElementById('generateSession');
const userTranscriptDiv = document.getElementById('userTranscript');
const systemResponseDiv = document.getElementById('systemResponse');
const historyDiv = document.getElementById('history');

// Initialize
function init() {
    // Generate initial session ID
    sessionId = generateSessionId();
    sessionIdInput.value = sessionId;

    // Event listeners
    recordButton.addEventListener('mousedown', startRecording);
    recordButton.addEventListener('mouseup', stopRecording);
    recordButton.addEventListener('touchstart', startRecording);
    recordButton.addEventListener('touchend', stopRecording);
    
    // Prevent context menu on long press
    recordButton.addEventListener('contextmenu', (e) => e.preventDefault());
    
    generateSessionBtn.addEventListener('click', () => {
        sessionId = generateSessionId();
        sessionIdInput.value = sessionId;
        updateStatus('New session created');
    });

    sessionIdInput.addEventListener('change', (e) => {
        sessionId = e.target.value.trim() || generateSessionId();
        sessionIdInput.value = sessionId;
    });

    // Initialize audio context
    audioContext = new (window.AudioContext || window.webkitAudioContext)();
}

// Generate unique session ID
function generateSessionId() {
    return `session-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;
}

// Update status message
function updateStatus(message, type = 'normal') {
    statusDiv.textContent = message;
    statusDiv.className = `status ${type}`;
}

// Start recording
async function startRecording(e) {
    e.preventDefault();
    
    if (isRecording) return;

    try {
        // Request microphone access
        const stream = await navigator.mediaDevices.getUserMedia({ 
            audio: {
                echoCancellation: true,
                noiseSuppression: true,
                sampleRate: 44100
            } 
        });

        // Create MediaRecorder
        const options = { mimeType: 'audio/webm' };
        mediaRecorder = new MediaRecorder(stream, options);
        audioChunks = [];

        mediaRecorder.ondataavailable = (event) => {
            if (event.data.size > 0) {
                audioChunks.push(event.data);
            }
        };

        mediaRecorder.onstop = async () => {
            // Stop all tracks
            stream.getTracks().forEach(track => track.stop());
            
            // Process the recorded audio
            await processRecording();
        };

        // Start recording
        mediaRecorder.start();
        isRecording = true;
        
        recordButton.classList.add('recording');
        updateStatus('🔴 Recording... Release to send', 'recording');

    } catch (error) {
        console.error('Error accessing microphone:', error);
        updateStatus('❌ Microphone access denied', 'error');
    }
}

// Stop recording
function stopRecording(e) {
    e.preventDefault();
    
    if (!isRecording || !mediaRecorder) return;

    mediaRecorder.stop();
    isRecording = false;
    
    recordButton.classList.remove('recording');
    updateStatus('⏳ Processing...', 'processing');
}

// Process recorded audio
async function processRecording() {
    if (audioChunks.length === 0) {
        updateStatus('No audio recorded', 'error');
        return;
    }

    // Create audio blob
    const audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
    
    // Send to backend
    await sendAudioToBackend(audioBlob);
}

// Send audio to backend
async function sendAudioToBackend(audioBlob) {
    try {
        updateStatus('📤 Sending audio...', 'processing');

        // Create form data
        const formData = new FormData();
        formData.append('audio', audioBlob, 'recording.webm');
        formData.append('session_id', sessionId);
        formData.append('user_id', FIXED_USER_ID);

        // Send request
        const response = await fetch(AUDIO_ENDPOINT, {
            method: 'POST',
            body: formData
        });

        if (!response.ok) {
            const errorData = await response.json();
            throw new Error(errorData.error || `HTTP ${response.status}`);
        }

        // Extract headers
        const transcript = response.headers.get('X-Transcript') || 'N/A';
        const replyText = response.headers.get('X-Reply-Text') || 'N/A';
        const traceId = response.headers.get('X-Trace-Id');

        // Update UI with transcript and response
        userTranscriptDiv.textContent = transcript;
        systemResponseDiv.textContent = replyText;

        // Add to history
        addToHistory(transcript, replyText);

        updateStatus('🔊 Playing response...', 'playing');

        // Get audio stream and play
        const audioData = await response.arrayBuffer();
        await playAudioResponse(audioData);

        updateStatus('✅ Ready', 'normal');

    } catch (error) {
        console.error('Error sending audio:', error);
        updateStatus(`❌ Error: ${error.message}`, 'error');
        
        // Show error in UI
        systemResponseDiv.textContent = `Error: ${error.message}`;
    }
}

// Play audio response
async function playAudioResponse(audioData) {
    try {
        // Stop any currently playing audio
        if (currentAudioSource) {
            currentAudioSource.stop();
            currentAudioSource = null;
        }

        // Decode audio data
        const audioBuffer = await audioContext.decodeAudioData(audioData);

        // Create source
        currentAudioSource = audioContext.createBufferSource();
        currentAudioSource.buffer = audioBuffer;
        currentAudioSource.connect(audioContext.destination);

        // Play
        currentAudioSource.start(0);

        // Handle completion
        currentAudioSource.onended = () => {
            currentAudioSource = null;
            updateStatus('✅ Ready', 'normal');
        };

    } catch (error) {
        console.error('Error playing audio:', error);
        updateStatus('❌ Error playing audio', 'error');
    }
}

// Add conversation to history
function addToHistory(userMessage, systemMessage) {
    const historyItem = document.createElement('div');
    historyItem.className = 'history-item';
    
    const timestamp = new Date().toLocaleTimeString();
    
    historyItem.innerHTML = `
        <div class="history-user">You (${timestamp}):</div>
        <div class="history-text">${escapeHtml(userMessage)}</div>
        <div class="history-system">System:</div>
        <div class="history-text">${escapeHtml(systemMessage)}</div>
    `;
    
    historyDiv.insertBefore(historyItem, historyDiv.firstChild);
}

// Escape HTML to prevent XSS
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// Initialize on page load
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
} else {
    init();
}
