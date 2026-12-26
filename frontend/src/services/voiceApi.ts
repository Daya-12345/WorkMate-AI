export interface TranscribeApiResponse {
  transcript: string
  provider: string
  model: string
}

export class VoiceApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'VoiceApiError'
    this.status = status
  }
}

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
).replace(/\/+$/, '')

export async function transcribeAudio(
  audioBlob: Blob,
  language?: string,
): Promise<TranscribeApiResponse> {
  const formData = new FormData()
  const ext = audioBlob.type.includes('wav')
    ? 'wav'
    : audioBlob.type.includes('ogg')
      ? 'ogg'
      : audioBlob.type.includes('mp4') || audioBlob.type.includes('m4a')
        ? 'm4a'
        : audioBlob.type.includes('mpeg') || audioBlob.type.includes('mp3')
          ? 'mp3'
          : 'webm'

  formData.append('file', audioBlob, `recording.${ext}`)
  if (language) {
    formData.append('language', language)
  }

  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/voice/transcribe`, {
      method: 'POST',
      body: formData,
    })
  } catch {
    throw new VoiceApiError('Unable to reach backend transcription service.', 0)
  }

  if (!response.ok) {
    let detail = 'Speech-to-text transcription failed.'
    try {
      const body = (await response.json()) as { detail?: string }
      if (typeof body.detail === 'string' && body.detail.trim()) {
        detail = body.detail
      }
    } catch {
      // Ignore parse error
    }
    throw new VoiceApiError(detail, response.status)
  }

  return (await response.json()) as TranscribeApiResponse
}

export async function synthesizeSpeech(text: string): Promise<Blob> {
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/voice/synthesize`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    })
  } catch {
    throw new VoiceApiError('Unable to reach backend text-to-speech service.', 0)
  }

  if (!response.ok) {
    let detail = 'Text-to-speech synthesis failed.'
    try {
      const body = (await response.json()) as { detail?: string }
      if (typeof body.detail === 'string' && body.detail.trim()) {
        detail = body.detail
      }
    } catch {
      // Ignore parse error
    }
    throw new VoiceApiError(detail, response.status)
  }

  return await response.blob()
}
