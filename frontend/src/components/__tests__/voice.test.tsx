import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ChatInput } from '../ChatInput'
import { ChatMessage } from '../ChatMessage'
import { useSpeechSynthesis } from '../../hooks/useSpeechSynthesis'
import * as voiceApi from '../../services/voiceApi'
import type { ChatMessageItem } from '../../types/chat'

class MockSpeechRecognition {
  lang = 'en-IN'
  continuous = false
  interimResults = true
  maxAlternatives = 1
  onstart: (() => void) | null = null
  onresult: ((event: unknown) => void) | null = null
  onerror: ((event: { error: string }) => void) | null = null
  onend: (() => void) | null = null

  static latestInstance: MockSpeechRecognition | null = null

  constructor() {
    MockSpeechRecognition.latestInstance = this
  }

  start = vi.fn(() => {
    this.onstart?.()
  })

  stop = vi.fn(() => {
    this.onend?.()
  })

  abort = vi.fn(() => {
    this.onend?.()
  })
}

function TtsHarness({ messages }: { messages: ChatMessageItem[] }) {
  const {
    isSupported,
    activeEngine,
    fallbackNotice,
    speakingMessageId,
    speak,
    stop,
  } = useSpeechSynthesis()
  return (
    <div>
      {fallbackNotice && <div role="status">{fallbackNotice}</div>}
      {messages.map((m) => (
        <ChatMessage
          key={m.id}
          message={m}
          ttsSupported={isSupported}
          ttsEngine={activeEngine}
          isSpeaking={speakingMessageId === m.id}
          onSpeak={speak}
          onStopSpeaking={stop}
        />
      ))}
    </div>
  )
}

describe('Stage 9 & 9.5 Voice Integration (Groq Whisper, ElevenLabs & Browser Fallback)', () => {
  const originalSpeechRecognition = (window as unknown as Record<string, unknown>)
    .SpeechRecognition
  const originalWebkitSpeechRecognition = (window as unknown as Record<string, unknown>)
    .webkitSpeechRecognition
  const originalSpeechSynthesis = window.speechSynthesis
  const originalUtterance = window.SpeechSynthesisUtterance
  const originalAudio = window.Audio
  const originalCreateObjectURL = URL.createObjectURL
  const originalRevokeObjectURL = URL.revokeObjectURL

  beforeEach(() => {
    MockSpeechRecognition.latestInstance = null
    ;(window as unknown as Record<string, unknown>).SpeechRecognition =
      MockSpeechRecognition

    const mockSpeechSynthesis = {
      cancel: vi.fn(),
      speak: vi.fn(),
      getVoices: vi.fn(() => []),
      onvoiceschanged: null,
    }
    Object.defineProperty(window, 'speechSynthesis', {
      configurable: true,
      value: mockSpeechSynthesis,
    })

    class MockUtterance {
      text: string
      rate = 1
      voice: unknown = null
      onend: (() => void) | null = null
      onerror: (() => void) | null = null
      constructor(text: string) {
        this.text = text
      }
    }
    Object.defineProperty(window, 'SpeechSynthesisUtterance', {
      configurable: true,
      value: MockUtterance,
    })

    URL.createObjectURL = vi.fn(() => 'blob:mock-audio-url')
    URL.revokeObjectURL = vi.fn()
  })

  afterEach(() => {
    ;(window as unknown as Record<string, unknown>).SpeechRecognition =
      originalSpeechRecognition
    ;(window as unknown as Record<string, unknown>).webkitSpeechRecognition =
      originalWebkitSpeechRecognition
    Object.defineProperty(window, 'speechSynthesis', {
      configurable: true,
      value: originalSpeechSynthesis,
    })
    Object.defineProperty(window, 'SpeechSynthesisUtterance', {
      configurable: true,
      value: originalUtterance,
    })
    window.Audio = originalAudio
    URL.createObjectURL = originalCreateObjectURL
    URL.revokeObjectURL = originalRevokeObjectURL
    vi.restoreAllMocks()
  })

  it('1 & 2. renders mic control in supported and unsupported browser states', () => {
    const onSend = vi.fn()
    const { unmount } = render(<ChatInput onSend={onSend} />)
    expect(screen.getByRole('button', { name: /start voice input/i })).toBeEnabled()
    unmount()

    delete (window as unknown as Record<string, unknown>).SpeechRecognition
    delete (window as unknown as Record<string, unknown>).webkitSpeechRecognition
    render(<ChatInput onSend={onSend} />)
    expect(
      screen.getByRole('button', { name: /voice input unavailable/i }),
    ).toBeDisabled()
  })

  it('3, 4 & 5. starts/stops recognition, shows transcript in input, and waits for user confirmation', () => {
    const onSend = vi.fn()
    render(<ChatInput onSend={onSend} />)

    fireEvent.click(screen.getByRole('button', { name: /start voice input/i }))
    expect(MockSpeechRecognition.latestInstance?.start).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('status')).toHaveTextContent(/listening/i)

    act(() => {
      MockSpeechRecognition.latestInstance?.onresult?.({
        results: {
          length: 1,
          0: { isFinal: true, 0: { transcript: 'What is the leave policy?' } },
        },
      })
    })

    const textarea = screen.getByRole('textbox') as HTMLTextAreaElement
    expect(textarea.value).toBe('What is the leave policy?')
    expect(onSend).not.toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: /stop voice input/i }))
    expect(MockSpeechRecognition.latestInstance?.stop).toHaveBeenCalledTimes(1)

    fireEvent.click(screen.getByRole('button', { name: /send message/i }))
    expect(onSend).toHaveBeenCalledWith('What is the leave policy?')
  })

  it('6. handles microphone permission denial gracefully while keeping text chat usable', () => {
    const onSend = vi.fn()
    render(<ChatInput onSend={onSend} />)

    fireEvent.click(screen.getByRole('button', { name: /start voice input/i }))
    act(() => {
      MockSpeechRecognition.latestInstance?.onerror?.({ error: 'not-allowed' })
    })

    expect(screen.getByRole('status')).toHaveTextContent(
      /microphone permission was denied/i,
    )

    fireEvent.change(screen.getByRole('textbox'), {
      target: { value: 'How do I reset my password?' },
    })
    fireEvent.click(screen.getByRole('button', { name: /send message/i }))
    expect(onSend).toHaveBeenCalledWith('How do I reset my password?')
  })

  it('7. plays ElevenLabs TTS audio via backend API and revokes object URL on stop', async () => {
    const playSpy = vi.fn().mockResolvedValue(undefined)
    const pauseSpy = vi.fn()
    class MockAudio {
      src: string
      playbackRate = 1
      onended: (() => void) | null = null
      onerror: (() => void) | null = null
      play = playSpy
      pause = pauseSpy
      constructor(url: string) {
        this.src = url
      }
    }
    window.Audio = MockAudio as unknown as typeof Audio

    const synthSpy = vi
      .spyOn(voiceApi, 'synthesizeSpeech')
      .mockResolvedValue(new Blob(['mp3'], { type: 'audio/mpeg' }))

    const messages: ChatMessageItem[] = [
      {
        id: 'm1',
        role: 'assistant',
        content: 'Employees receive 12 Casual Leave days per year.',
        timestamp: '2026-12-20T00:00:00Z',
        questionCategory: 'hr_policy',
      },
    ]

    render(<TtsHarness messages={messages} />)

    fireEvent.click(screen.getByRole('button', { name: /read answer aloud/i }))

    await waitFor(() => {
      expect(synthSpy).toHaveBeenCalledWith(
        'Employees receive 12 Casual Leave days per year.',
      )
      expect(playSpy).toHaveBeenCalledTimes(1)
    })

    expect(screen.getByRole('button', { name: /stop reading aloud/i })).toHaveTextContent(
      /elevenlabs/i,
    )

    fireEvent.click(screen.getByRole('button', { name: /stop reading aloud/i }))
    expect(pauseSpy).toHaveBeenCalledTimes(1)
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:mock-audio-url')
  })

  it('8 & 9. falls back to browser TTS when ElevenLabs fails and prevents overlapping speech', async () => {
    vi.spyOn(voiceApi, 'synthesizeSpeech').mockRejectedValue(
      new voiceApi.VoiceApiError('Text-to-speech quota or rate limit exceeded.', 429),
    )

    const messages: ChatMessageItem[] = [
      {
        id: 'm1',
        role: 'assistant',
        content: 'First answer.',
        timestamp: '2026-12-20T00:00:00Z',
      },
      {
        id: 'm2',
        role: 'assistant',
        content: 'Second answer.',
        timestamp: '2026-12-20T00:01:00Z',
      },
    ]

    render(<TtsHarness messages={messages} />)

    const listenBtns = screen.getAllByRole('button', {
      name: /read answer aloud/i,
    })
    fireEvent.click(listenBtns[0])

    await waitFor(() => {
      expect(window.speechSynthesis.speak).toHaveBeenCalledTimes(1)
      expect(screen.getByRole('status')).toHaveTextContent(/browser text-to-speech fallback/i)
    })

    // Play second message -> cancels first
    fireEvent.click(screen.getByRole('button', { name: /read answer aloud/i }))
    await waitFor(() => {
      expect(window.speechSynthesis.speak).toHaveBeenCalledTimes(2)
    })
    expect(window.speechSynthesis.cancel).toHaveBeenCalled()
  })

  it('10. preserves existing Enter-to-send text chat behavior', () => {
    const onSend = vi.fn()
    render(<ChatInput onSend={onSend} />)

    const textarea = screen.getByRole('textbox')
    fireEvent.change(textarea, { target: { value: 'What is the WFH policy?' } })
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: false })

    expect(onSend).toHaveBeenCalledWith('What is the WFH policy?')
  })
})
