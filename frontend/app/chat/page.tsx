'use client'

import { useState, useEffect, useRef } from 'react'
import { useQuery, useMutation, useQueryClient, keepPreviousData } from '@tanstack/react-query'
import { chatApi } from '@/lib/api'
import toast from 'react-hot-toast'
import ReactMarkdown from 'react-markdown'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { oneDark } from 'react-syntax-highlighter/dist/cjs/styles/prism'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import 'katex/dist/katex.min.css'
import axios from 'axios'
import Link from 'next/link'
import ErrorBoundary from '@/components/ErrorBoundary'

// Custom code block component with syntax highlighting and copy button
function CodeBlock({ language, value }: { language: string; value: string }) {
  const [copied, setCopied] = useState(false)

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(value)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch (error) {
      console.error('Failed to copy:', error)
    }
  }

  return (
    <div className="group relative my-6 overflow-hidden rounded-2xl border border-white/10 bg-slate-900/80 shadow-2xl backdrop-blur-xl">
      <div className="flex items-center justify-between rounded-t-2xl bg-gradient-to-r from-slate-800 to-slate-800/80 px-4 py-2.5 border-b border-white/10">
        <span className="text-xs font-semibold text-cyan-300 uppercase tracking-wider">{language || 'code'}</span>
        <button
          onClick={handleCopy}
          className="flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium text-slate-300 transition-all duration-300 hover:border-cyan-300/30 hover:bg-cyan-500/10 hover:text-cyan-300 hover:scale-105"
          title="Copy code"
        >
          {copied ? (
            <>
              <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
              </svg>
              <span className="font-semibold text-emerald-300">Copied!</span>
            </>
          ) : (
            <>
              <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2M8 12h8a2 2 0 012 2v6a2 2 0 01-2 2H8a2 2 0 01-2-2v-6a2 2 0 012-2z" />
              </svg>
              <span>Copy</span>
            </>
          )}
        </button>
      </div>
      <SyntaxHighlighter
        language={language || 'text'}
        style={oneDark}
        customStyle={{
          margin: 0,
          borderTopLeftRadius: 0,
          borderTopRightRadius: 0,
          borderBottomLeftRadius: '1rem',
          borderBottomRightRadius: '1rem',
          padding: '1rem',
          fontSize: '0.875rem',
        }}
        showLineNumbers={true}
      >
        {value}
      </SyntaxHighlighter>
    </div>
  )
}

// References component like ChatGPT
function ReferencesSection({ sources }: { sources: any[] }) {
  const [isExpanded, setIsExpanded] = useState(false)
  
  if (!sources || sources.length === 0) return null
  
  return (
    <div className="mt-4 border-t border-white/10 pt-4">
      <button
        onClick={() => setIsExpanded(!isExpanded)}
        className="flex w-full items-center gap-2 text-sm font-medium text-slate-300 transition-colors duration-300 hover:text-cyan-300"
      >
        <svg
          className={`h-4 w-4 transition-transform duration-300 ${isExpanded ? 'rotate-180' : ''}`}
          fill="none"
          stroke="currentColor"
          viewBox="0 0 24 24"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
        <span>
          {sources.length} NCERT {sources.length === 1 ? 'Source' : 'Sources'}
        </span>
      </button>
      
      {isExpanded && (
        <div className="mt-4 space-y-3">
          {sources.map((source, idx) => (
            <div
              key={idx}
              className="group flex items-start gap-3 rounded-xl border border-white/10 bg-white/5 p-3 backdrop-blur-xl transition-all duration-300 hover:border-cyan-300/30 hover:bg-white/10 hover:shadow-lg hover:shadow-cyan-500/10"
            >
              <span className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-cyan-500 to-emerald-500 text-xs font-bold text-white shadow-lg">
                {source.id || idx + 1}
              </span>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-semibold text-white truncate">
                  {source.book_name || 'Textbook'}
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  {source.chapter_name || `Chapter ${source.chapter}`}, Page {source.page}
                </p>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

// Chat Session Item with delete and rename
function ChatSessionItem({ 
  session, 
  isSelected, 
  onSelect, 
  onDelete, 
  onRename 
}: { 
  session: any
  isSelected: boolean
  onSelect: () => void
  onDelete: () => void
  onRename: (newTitle: string) => void
}) {
  const [isEditing, setIsEditing] = useState(false)
  const [editTitle, setEditTitle] = useState(session.title || 'New Chat')
  const [isHovered, setIsHovered] = useState(false)
  
  const handleSaveRename = () => {
    if (editTitle.trim()) {
      onRename(editTitle.trim())
      setIsEditing(false)
    }
  }
  
  return (
    <div
      className={`group relative w-full rounded-xl transition-all duration-300 ${
        isSelected
          ? 'bg-gradient-to-r from-cyan-500/20 to-emerald-500/20 border-2 border-cyan-300/40 text-cyan-100 shadow-lg shadow-cyan-500/20'
          : 'border border-white/10 hover:border-white/20 hover:bg-white/10 text-slate-300'
      }`}
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={() => setIsHovered(false)}
    >
      {isEditing ? (
        <div className="p-3">
          <input
            type="text"
            value={editTitle}
            onChange={(e) => setEditTitle(e.target.value)}
            onBlur={handleSaveRename}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                handleSaveRename()
              } else if (e.key === 'Escape') {
                setEditTitle(session.title || 'New Chat')
                setIsEditing(false)
              }
            }}
            className="w-full rounded-lg border border-white/20 bg-white/10 px-3 py-2 text-sm text-white placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-cyan-300/50 focus:border-cyan-300/50"
            autoFocus
          />
        </div>
      ) : (
        <>
          <button
            onClick={onSelect}
            className="w-full text-left p-3.5 pr-24"
          >
            <p className={`font-semibold truncate text-sm ${isSelected ? 'text-cyan-100' : 'text-slate-200'}`}>{session.title || 'New Chat'}</p>
            {session.subject && (
              <p className={`text-xs truncate mt-1 ${isSelected ? 'text-cyan-200/80' : 'text-slate-400'}`}>{session.subject}</p>
            )}
          </button>
          {(isHovered || isSelected) && (
            <div className="absolute right-2 top-1/2 -translate-y-1/2 flex gap-1.5">
              <button
                onClick={(e) => {
                  e.stopPropagation()
                  setIsEditing(true)
                }}
                className="rounded-lg border border-white/10 bg-white/5 p-1.5 text-slate-300 transition-all duration-300 hover:border-cyan-300/30 hover:bg-cyan-500/10 hover:text-cyan-300 hover:scale-110"
                title="Rename chat"
              >
                <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
                </svg>
              </button>
              <button
                onClick={(e) => {
                  e.stopPropagation()
                  onDelete()
                }}
                className="rounded-lg border border-white/10 bg-white/5 p-1.5 text-red-400 transition-all duration-300 hover:border-red-400/30 hover:bg-red-500/10 hover:text-red-300 hover:scale-110"
                title="Delete chat"
              >
                <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                </svg>
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}

function Home() {
  const [selectedSession, setSelectedSession] = useState<number | null>(null)
  const [message, setMessage] = useState('')
  const [isThinking, setIsThinking] = useState(false)
  const [editingMessageId, setEditingMessageId] = useState<number | null>(null)
  const [editingContent, setEditingContent] = useState('')
  const [isSavingEdit, setIsSavingEdit] = useState(false)
  const [historyDropdownOpen, setHistoryDropdownOpen] = useState(false)
  const [regeneratingAssistantId, setRegeneratingAssistantId] = useState<number | null>(null)
  const [showInitialLoader, setShowInitialLoader] = useState(true)
  const [generationStartTime, setGenerationStartTime] = useState<number | null>(null)
  const [elapsedTime, setElapsedTime] = useState<number>(0)
  const [responseTimes, setResponseTimes] = useState<Record<number, number>>({})
  const [disabledMessageIds, setDisabledMessageIds] = useState<Set<number>>(new Set())
  const [pendingUserMessage, setPendingUserMessage] = useState<string | null>(null)
  const [stoppedUserMessageIds, setStoppedUserMessageIds] = useState<Set<number>>(new Set()) // Track user messages that were stopped
  const [currentRequestUserMessageId, setCurrentRequestUserMessageId] = useState<number | null>(null) // Track the current request's user message ID
  const [isStopped, setIsStopped] = useState(false) // Track if generation was stopped
  const queryClient = useQueryClient()
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const chatContainerRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const abortControllerRef = useRef<AbortController | null>(null)
  const hasAutoCreatedSession = useRef<boolean>(false) // Track if we've auto-created a session

  useEffect(() => {
    let intervalId: number | undefined

    if (isThinking && generationStartTime) {
      intervalId = window.setInterval(() => {
        setElapsedTime(Date.now() - generationStartTime)
      }, 100)
    } else if (!isThinking) {
      setElapsedTime(0)
    }

    return () => {
      if (intervalId !== undefined) {
        window.clearInterval(intervalId)
      }
    }
  }, [isThinking, generationStartTime])

  const formatDuration = (ms: number) => {
    if (!ms || ms <= 0) return '0.0s'
    const seconds = ms / 1000
    if (seconds < 60) {
      return `${seconds.toFixed(1)}s`
    }
    const minutes = Math.floor(seconds / 60)
    const remainingSeconds = seconds - minutes * 60
    return `${minutes}m ${remainingSeconds.toFixed(1)}s`
  }

  const startGeneration = () => {
    setIsThinking(true)
    setGenerationStartTime(Date.now())
    setElapsedTime(0)
  }

  const {
    data: sessions = [],
    error: sessionsError,
    isLoading: sessionsLoading,
    isFetching: sessionsFetching,
  } = useQuery<any[]>({
    queryKey: ['chat-sessions'],
    queryFn: async () => {
      try {
        return await chatApi.getSessions()
      } catch (error: any) {
        // If it's a timeout or connection error, return empty array instead of throwing
        if (error.code === 'ECONNREFUSED' || error.message?.includes('Network Error') || error.message?.includes('ERR_CONNECTION_REFUSED')) {
          console.warn('Cannot connect to server. Please ensure backend is running.')
          return []
        }
        if (error.code === 'ECONNABORTED' || error.message?.includes('timeout')) {
          console.warn('Sessions request timed out, returning empty array')
          return []
        }
        throw error
      }
    },
    retry: (failureCount, error: any) => {
      // Don't retry on timeout errors
      if (error?.code === 'ECONNABORTED' || error?.message?.includes('timeout')) {
        return false
      }
      // Retry up to 2 times for other errors
      return failureCount < 2
    },
    retryDelay: (attemptIndex) => Math.min(1000 * 2 ** attemptIndex, 3000), // Exponential backoff
    staleTime: 30_000,
    placeholderData: keepPreviousData,
    refetchOnWindowFocus: false, // Don't refetch on window focus to avoid unnecessary requests
    gcTime: 5 * 60 * 1000, // Keep in cache for 5 minutes
  })

  const {
    data: messages = [],
    error: messagesError,
    isLoading: messagesLoading,
    isFetching: messagesFetching,
  } = useQuery<any[]>({
    queryKey: ['chat-messages', selectedSession],
    queryFn: async () => {
      try {
        return await chatApi.getMessages(selectedSession!)
      } catch (error: any) {
        // If session not found (404), clear the selected session and return empty array
        if (error?.response?.status === 404) {
          console.warn('Session not found, clearing selection')
          setSelectedSession(null)
          return []
        }
        // If it's a timeout, return empty array
        if (error?.code === 'ECONNABORTED' || error?.message?.includes('timeout')) {
          console.warn('Messages request timed out, returning empty array')
          return []
        }
        throw error
      }
    },
    enabled: !!selectedSession,
    retry: (failureCount, error: any) => {
      // Don't retry on 404 (session not found) or timeout
      if (error?.response?.status === 404 || error?.code === 'ECONNABORTED' || error?.message?.includes('timeout')) {
        return false
      }
      // Retry once for other errors
      return failureCount < 1
    },
    staleTime: 5_000,
    placeholderData: keepPreviousData,
  })

  const createSessionMutation = useMutation({
    mutationFn: async () => {
      try {
        return await chatApi.createSession('New Chat')
      } catch (error: any) {
        // Provide better error messages
        if (error.code === 'ECONNREFUSED' || error.message?.includes('Network Error') || error.message?.includes('ERR_CONNECTION_REFUSED')) {
          throw new Error('Cannot connect to server. Please ensure the backend is running on http://localhost:8000')
        }
        if (error.code === 'ECONNABORTED' || error.message?.includes('timeout')) {
          throw new Error('Request timed out. The server may be starting up or the database connection is slow. Please try again.')
        }
        if (error.response?.status === 503) {
          throw new Error('Database connection error. Please try again in a moment.')
        }
        throw error
      }
    },
    onSuccess: (newSession) => {
      queryClient.invalidateQueries({ queryKey: ['chat-sessions'] })
      setSelectedSession(newSession.id)
      setHistoryDropdownOpen(false)
      setMessage('') // Clear message after session is created
      hasAutoCreatedSession.current = false // Reset flag after successful creation
    },
    onError: (error: any) => {
      console.error('Failed to create session:', error)
      const errorMessage = error.message || error.response?.data?.detail || 'Failed to create chat session'
      toast.error(errorMessage, { duration: 5000 })
      hasAutoCreatedSession.current = false // Reset flag on error so we can retry
    },
    retry: (failureCount, error: any) => {
      // Don't retry on timeout or 503 errors
      if (error?.code === 'ECONNABORTED' || error?.message?.includes('timeout') || error?.response?.status === 503) {
        return false
      }
      // Retry once for other errors
      return failureCount < 1
    },
    retryDelay: 1500, // Wait 1.5 seconds before retry
  })

  // Select most recent session on load, or auto-create new session if none exist
  useEffect(() => {
    // Only run once when sessions finish loading and no session is selected
    if (!sessionsLoading && sessions !== undefined && !selectedSession && !hasAutoCreatedSession.current && !createSessionMutation.isPending) {
      // If sessions exist, select the most recent one
      if (Array.isArray(sessions) && sessions.length > 0) {
        setSelectedSession(sessions[0].id)
      } else {
        // If no sessions exist, automatically create a new one
        hasAutoCreatedSession.current = true
        createSessionMutation.mutate()
      }
    }
  }, [sessionsLoading, sessions, selectedSession, createSessionMutation])

  useEffect(() => {
    scrollToBottom()
  }, [messages, isThinking, pendingUserMessage])

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    if (sessionsError) {
      const errorMessage = (sessionsError as any)?.response?.data?.detail || 
                          (sessionsError as any)?.message || 
                          'Failed to load chat sessions'
      toast.error(`Failed to load chat sessions: ${errorMessage}`, {
        duration: 6000,
      })
      console.error('Sessions error:', sessionsError)
    }
  }, [sessionsError])

  useEffect(() => {
    if (!sessionsLoading) {
      setShowInitialLoader(false)
    }
  }, [sessionsLoading])

  useEffect(() => {
    const timeout = setTimeout(() => {
      setShowInitialLoader(false)
    }, 5000)

    return () => clearTimeout(timeout)
  }, [])

  useEffect(() => {
    if (messagesError) {
      const error = messagesError as any
      // Don't show error toast for 404 (session not found) - it's handled by clearing selection
      if (error?.response?.status === 404) {
        return
      }
      const errorMessage = error?.response?.data?.detail || error?.message || 'Failed to load messages'
      toast.error(errorMessage, { duration: 4000 })
    }
  }, [messagesError])

  // Auto-resize textarea
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 200)}px`
    }
  }, [message])

  const sendMessageMutation = useMutation({
    mutationFn: async ({
      messageText,
      regenerateUserMessageId,
      replaceAssistantMessageId,
    }: {
      messageText: string
      regenerateUserMessageId?: number
      replaceAssistantMessageId?: number
    }) => {
      if (!selectedSession) {
        throw new Error('No session selected')
      }
      
      // Verify session still exists in the sessions list (prevent sending to deleted sessions)
      const currentSessions = queryClient.getQueryData(['chat-sessions']) as any[]
      if (currentSessions && Array.isArray(currentSessions)) {
        const sessionExists = currentSessions.some((s: any) => s.id === selectedSession)
        if (!sessionExists) {
          // Session was deleted, clear selection
          setSelectedSession(null)
          throw new Error('This chat session was deleted. Please select another chat or create a new one.')
        }
      }
      
      const controller = new AbortController()
      abortControllerRef.current = controller
      
      return await chatApi.sendMessage(selectedSession, messageText, {
        signal: controller.signal,
        regenerateUserMessageId,
        replaceAssistantMessageId,
      })
    },
    onSuccess: (data) => {
      // Check if this response is for a stopped message
      const userMessageId = data?.user_message?.id || currentRequestUserMessageId
      if (userMessageId && stoppedUserMessageIds.has(userMessageId)) {
        // This response is for a stopped message, ignore it completely
        console.log('Ignoring response for stopped message:', userMessageId)
        setCurrentRequestUserMessageId(null)
        setIsThinking(false)
        setGenerationStartTime(null)
        setElapsedTime(0)
        setPendingUserMessage(null)
        // Don't invalidate queries or do anything else - just ignore this response
        return
      }
      
      // Also check if thinking was stopped (abort controller was called)
      // This is a safety check in case the response arrives after stop was clicked
      if (!isThinking && abortControllerRef.current?.signal.aborted) {
        // Request was stopped, ignore this response
        console.log('Ignoring response - request was stopped')
        if (userMessageId) {
          setStoppedUserMessageIds((prev) => new Set(prev).add(userMessageId))
        }
        setCurrentRequestUserMessageId(null)
        setPendingUserMessage(null)
        return
      }
      
      if (generationStartTime) {
        const duration = Date.now() - generationStartTime
        if (data?.assistant_message?.id) {
          setResponseTimes((prev) => ({
            ...prev,
            [data.assistant_message.id]: duration,
          }))
        }
      }
      setGenerationStartTime(null)
      setElapsedTime(0)
      
      // Track the user message ID for this request
      if (data?.user_message?.id) {
        setCurrentRequestUserMessageId(data.user_message.id)
      }
      
      // Invalidate queries to refetch messages (this will include the new user and assistant messages)
      queryClient.invalidateQueries({ queryKey: ['chat-messages', selectedSession] })
      queryClient.invalidateQueries({ queryKey: ['chat-sessions'] })
      
      setMessage('')
      setIsThinking(false)
      setRegeneratingAssistantId(null)
      setDisabledMessageIds(new Set()) // Clear disabled messages on success
      
      // Clear pending message only after backend message is confirmed to be loaded
      // Use a retry mechanism to check if the backend message exists
      const pendingContent = pendingUserMessage
      const checkAndClearPending = () => {
        const currentMessages = queryClient.getQueryData(['chat-messages', selectedSession]) as any[]
        if (currentMessages && Array.isArray(currentMessages)) {
          const backendMessageExists = currentMessages.some((msg: any) => 
            msg.role === 'user' && msg.content === pendingContent
          )
          if (backendMessageExists) {
            setPendingUserMessage(null)
          } else {
            // Retry after a short delay if message not found yet
            setTimeout(checkAndClearPending, 100)
          }
        } else {
          // Retry after a short delay if messages not loaded yet
          setTimeout(checkAndClearPending, 100)
        }
      }
      // Start checking after a short delay to allow refetch to complete
      setTimeout(checkAndClearPending, 200)
      
      if (data.session) {
        queryClient.invalidateQueries({ queryKey: ['chat-sessions'] })
      }
    },
    onError: (error: any) => {
      setIsThinking(false)
      setRegeneratingAssistantId(null)
      setGenerationStartTime(null)
      setElapsedTime(0)
      setDisabledMessageIds(new Set()) // Clear disabled messages on error
      
      if (axios.isCancel(error)) {
        // Request was cancelled (stop button clicked)
        // Mark the current user message as stopped so we ignore its response if it comes later
        if (currentRequestUserMessageId) {
          setStoppedUserMessageIds((prev) => new Set(prev).add(currentRequestUserMessageId))
        }
        // Also try to find the user message by content if we don't have the ID yet
        if (pendingUserMessage && selectedSession) {
          // We'll mark it when we get the message ID from the refetch
          queryClient.refetchQueries({ queryKey: ['chat-messages', selectedSession] }).then(() => {
            setTimeout(() => {
              const currentMessages = queryClient.getQueryData(['chat-messages', selectedSession]) as any[]
              if (currentMessages && Array.isArray(currentMessages)) {
                // Find the most recent user message matching the pending content
                const matchingMessage = [...currentMessages]
                  .sort((a: any, b: any) => {
                    const aTime = a.created_at ? new Date(a.created_at).getTime() : 0
                    const bTime = b.created_at ? new Date(b.created_at).getTime() : 0
                    return bTime - aTime // Most recent first
                  })
                  .find((msg: any) => 
                    msg.role === 'user' && 
                    msg.content === pendingUserMessage &&
                    (Date.now() - new Date(msg.created_at).getTime()) < 60000 // Within last minute
                  )
                
                if (matchingMessage) {
                  setStoppedUserMessageIds((prev) => new Set(prev).add(matchingMessage.id))
                }
              }
            }, 100)
          })
        }
        setPendingUserMessage(null) // Clear pending message
        setCurrentRequestUserMessageId(null)
        return
      }
      
      setPendingUserMessage(null) // Clear pending message
      setCurrentRequestUserMessageId(null)
      
      // Handle 404 - session not found (likely deleted)
      if (error.response?.status === 404) {
        const errorDetail = error.response?.data?.detail || ''
        if (errorDetail.includes('session not found') || errorDetail.includes('Chat session not found')) {
          // Session was deleted, clear selection and show message
          setSelectedSession(null)
          queryClient.invalidateQueries({ queryKey: ['chat-sessions'] })
          toast.error('This chat session was deleted. Please select another chat or create a new one.', {
            duration: 5000,
          })
          return
        }
      }
      
      // Extract error message
      let errorMessage = 'Failed to send message'
      if (error.response?.data?.detail) {
        errorMessage = error.response.data.detail
      } else if (error.message) {
        errorMessage = error.message
      }
      
      // Show user-friendly error messages
      if (errorMessage.includes('Ollama') || errorMessage.includes('ollama')) {
        if (errorMessage.includes('not running') || errorMessage.includes('cannot connect')) {
          toast.error('Ollama server is not running. Please start it with: ollama serve', {
            duration: 6000,
          })
        } else if (errorMessage.includes('timeout')) {
          toast.error('Request timed out. Ollama is taking too long to respond. Please check if Ollama is running.', {
            duration: 6000,
          })
        } else {
          toast.error(errorMessage, { duration: 6000 })
        }
      } else {
        toast.error(errorMessage, { duration: 4000 })
      }
    },
  })

  const handleSendMessage = async () => {
    const messageToSend = message.trim()
    if (!messageToSend || !selectedSession) return
    
    if (messageToSend.length > 5000) {
      toast.error('Message is too long (max 5000 characters)')
      return
    }
    
    // Clear current request tracking (new message is being sent)
    setCurrentRequestUserMessageId(null)
    setIsStopped(false) // Reset stopped flag when sending new message
    
    // Clean up old stopped message IDs (older than 5 minutes) to prevent memory leaks
    // We keep recent ones to filter out late responses
    if (stoppedUserMessageIds.size > 0 && selectedSession) {
      const currentMessages = queryClient.getQueryData(['chat-messages', selectedSession]) as any[]
      if (currentMessages && Array.isArray(currentMessages)) {
        const fiveMinutesAgo = Date.now() - 5 * 60 * 1000
        const validStoppedIds = new Set<number>()
        
        stoppedUserMessageIds.forEach((msgId) => {
          const msg = currentMessages.find((m: any) => m.id === msgId)
          if (msg && msg.created_at) {
            const msgTime = new Date(msg.created_at).getTime()
            // Keep if message is less than 5 minutes old
            if (msgTime > fiveMinutesAgo) {
              validStoppedIds.add(msgId)
            }
          }
        })
        
        setStoppedUserMessageIds(validStoppedIds)
      }
    }
    
    // Immediately show the message in chat (optimistic update)
    setPendingUserMessage(messageToSend)
    
    // Clear input immediately for better UX
    setMessage('')
    
    // Scroll to bottom to show the new message
    setTimeout(() => {
      if (chatContainerRef.current) {
        chatContainerRef.current.scrollTop = chatContainerRef.current.scrollHeight
      }
    }, 0)
    
    // Start thinking status
    startGeneration()
    
    // Send the message
    sendMessageMutation.mutate({ messageText: messageToSend })
  }

  const handleStopGeneration = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
      setIsThinking(false)
      setIsStopped(true) // Mark that generation was stopped
      setGenerationStartTime(null)
      setElapsedTime(0)
      
      // Mark the current request's user message as stopped
      // This will prevent its response from being shown if it arrives later
      if (currentRequestUserMessageId) {
        setStoppedUserMessageIds((prev) => new Set(prev).add(currentRequestUserMessageId))
      }
      
      // Also try to find and mark the user message by content
      if (pendingUserMessage && selectedSession) {
        queryClient.refetchQueries({ queryKey: ['chat-messages', selectedSession] }).then(() => {
          setTimeout(() => {
            const currentMessages = queryClient.getQueryData(['chat-messages', selectedSession]) as any[]
            if (currentMessages && Array.isArray(currentMessages)) {
              // Find the most recent user message matching the pending content
              const matchingMessage = [...currentMessages]
                .sort((a: any, b: any) => {
                  const aTime = a.created_at ? new Date(a.created_at).getTime() : 0
                  const bTime = b.created_at ? new Date(b.created_at).getTime() : 0
                  return bTime - aTime // Most recent first
                })
                .find((msg: any) => 
                  msg.role === 'user' && 
                  msg.content === pendingUserMessage &&
                  (Date.now() - new Date(msg.created_at).getTime()) < 60000 // Within last minute
                )
              
              if (matchingMessage) {
                setStoppedUserMessageIds((prev) => new Set(prev).add(matchingMessage.id))
              }
            }
          }, 100)
        })
      }
      
      setPendingUserMessage(null)
      setCurrentRequestUserMessageId(null)
    }
  }

  const handleEditMessage = (messageId: number, currentContent: string) => {
    setEditingMessageId(messageId)
    setEditingContent(currentContent)
  }

  const handleSaveEdit = async () => {
    if (!editingMessageId || !selectedSession || !editingContent.trim()) {
      toast.error('Please enter a message')
      return
    }
    
    if (isSavingEdit) {
      return // Prevent double-clicks
    }
    
    setIsSavingEdit(true)
    
    try {
      // Find the edited message index
      const editedMessageIndex = (messages as any[]).findIndex((m: any) => m.id === editingMessageId)
      
      // Immediately disable all messages after the edited one (for instant UI feedback)
      if (editedMessageIndex !== -1) {
        const messagesToDisable = (messages as any[])
          .slice(editedMessageIndex + 1)
          .map(m => m.id)
        setDisabledMessageIds(new Set(messagesToDisable))
      }
      
      const savedContent = editingContent.trim()
      
      // Close the edit mode immediately (before backend call)
      setEditingMessageId(null)
      setEditingContent('')
      
      // Update the message in the backend (this will also delete messages after it)
      await chatApi.updateMessage(selectedSession, editingMessageId, savedContent)
      
      // Invalidate and refetch to get fresh data from backend
      // This ensures the updated message replaces the old one without duplicates
      await queryClient.invalidateQueries({ queryKey: ['chat-messages', selectedSession] })
      await queryClient.refetchQueries({ queryKey: ['chat-messages', selectedSession] })
      
      // Clear disabled messages since they're now deleted from backend
      setDisabledMessageIds(new Set())
      
      // Show success message
      toast.success('Message updated and conversation reset')
      
      // Regenerate response after editing - use the existing message ID to avoid creating a duplicate
      // Store the message ID before it might be cleared
      const messageIdToRegenerate = editingMessageId
      
      // Wait a bit for the refetch to complete so we have the updated message
      await new Promise(resolve => setTimeout(resolve, 200))
      
      // Regenerate using the existing message ID (this won't create a new user message)
      // The backend will use the existing message instead of creating a new one
      startGeneration()
      sendMessageMutation.mutate({ 
        messageText: savedContent,
        regenerateUserMessageId: messageIdToRegenerate 
      })
    } catch (error: any) {
      console.error('Error updating message:', error)
      const errorMessage = error?.response?.data?.detail || error?.message || 'Failed to update message'
      toast.error(errorMessage)
      // Re-enable messages on error
      setDisabledMessageIds(new Set())
    } finally {
      setIsSavingEdit(false)
    }
  }

  const handleRegenerate = async (messageId: number) => {
    if (!selectedSession) return
    
    const message = (messages as any[]).find((m: any) => m.id === messageId)
    if (!message || message.role !== 'user') return

    const messageIndex = (messages as any[]).findIndex((m: any) => m.id === messageId)
    if (messageIndex !== -1) {
      const nextAssistant = (messages as any[]).find(
        (m: any, idx: number) => idx > messageIndex && m.role === 'assistant'
      )
      if (nextAssistant) {
        // Set regenerating ID to show thinking status in place of the old message
        // The old message will be deleted by backend, but we keep it visible to show thinking status
        setRegeneratingAssistantId(nextAssistant.id)
        // Start thinking status
      startGeneration()
      }
      
      // Send regeneration request (backend will delete old message and create new one)
      sendMessageMutation.mutate({
        messageText: message.content,
        regenerateUserMessageId: message.id,
        replaceAssistantMessageId: nextAssistant?.id,
      })
    }
  }

  const handleNewChat = () => {
    // Don't clear selectedSession immediately - show loading state instead
    setMessage('')
    createSessionMutation.mutate()
  }

  return (
    <ErrorBoundary>
    <div className="min-h-screen w-full bg-gradient-to-br from-slate-900 via-slate-950 to-slate-900 text-slate-100">
      <div className="fixed inset-0 bg-[radial-gradient(circle_at_top,_rgba(56,189,248,0.15),_transparent_60%)]" aria-hidden="true" />
      <div className="relative flex min-h-screen flex-col backdrop-blur-[2px]">
        {/* Enhanced Header */}
        <header className="sticky top-0 z-20 border-b border-white/10 bg-slate-900/80 backdrop-blur-2xl shadow-lg shadow-cyan-500/5">
          <div className="mx-auto flex w-full max-w-[1800px] items-center justify-between px-4 py-4 sm:px-6 lg:px-8">
            {/* Left side - Back button and Chat History */}
            <div className="flex items-center gap-3">
              <Link
                href="/"
                className="group flex items-center gap-2 rounded-xl border border-white/10 bg-white/5 px-4 py-2.5 text-sm font-medium text-slate-200 shadow-lg transition-all duration-300 hover:scale-105 hover:border-white/20 hover:bg-white/10 hover:shadow-xl"
                title="Back to Home"
              >
                <svg className="h-5 w-5 transition-transform group-hover:-translate-x-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 19l-7-7m0 0l7-7m-7 7h18" />
                </svg>
                <span className="hidden sm:inline">Home</span>
              </Link>
              
              {/* Enhanced Chat History Dropdown */}
              <div className="relative">
              <button
                onClick={() => setHistoryDropdownOpen(!historyDropdownOpen)}
                className="flex items-center gap-2 rounded-xl border border-white/10 bg-white/5 px-4 py-2.5 text-sm font-medium text-slate-200 shadow-lg transition-all duration-300 hover:scale-105 hover:border-white/20 hover:bg-white/10 hover:shadow-xl"
              >
                <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                </svg>
                <span className="hidden text-sm sm:inline">Chat History</span>
                <svg
                  className={`h-4 w-4 transition-transform duration-300 ${historyDropdownOpen ? 'rotate-180' : ''}`}
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                </svg>
              </button>
              
              {/* Dropdown Menu */}
              {historyDropdownOpen && (
                <>
                  <div className="fixed inset-0 z-10" onClick={() => setHistoryDropdownOpen(false)} />
                  <div className="absolute left-0 top-full z-20 mt-3 w-80 overflow-hidden rounded-2xl border border-white/10 bg-slate-900/90 shadow-2xl shadow-cyan-500/10 backdrop-blur-2xl">
                    {/* Clear All Button */}
                    {Array.isArray(sessions) && sessions.length > 0 && (
                      <div className="border-b border-white/10 p-3">
                        <button
                          onClick={async () => {
                            if (confirm('Are you sure you want to delete ALL chat sessions? This action cannot be undone.')) {
                              try {
                                await chatApi.clearAllSessions()
                                queryClient.invalidateQueries({ queryKey: ['chat-sessions'] })
                                setSelectedSession(null)
                                setHistoryDropdownOpen(false)
                                toast.success('All chats cleared successfully')
                              } catch (error: any) {
                                toast.error(error.response?.data?.detail || 'Failed to clear chats')
                              }
                            }
                          }}
                          className="w-full rounded-xl border border-red-400/30 bg-gradient-to-r from-red-500/90 to-red-600/90 px-4 py-2.5 text-sm font-semibold text-white shadow-lg transition-all duration-300 hover:scale-105 hover:border-red-400/50 hover:shadow-xl hover:shadow-red-500/30 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-400"
                        >
                          <span className="flex items-center justify-center gap-2">
                            <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                            </svg>
                            Clear All Chats
                          </span>
                        </button>
                      </div>
                    )}
                    <div className="max-h-96 overflow-y-auto p-3 scrollbar-thin scrollbar-thumb-cyan-500/30 scrollbar-track-transparent">
                      {sessionsLoading || sessionsFetching ? (
                        <div className="flex items-center justify-center py-12 text-sm text-slate-400">
                          <div className="h-6 w-6 animate-spin rounded-full border-2 border-cyan-300 border-t-transparent" />
                          <span className="ml-3 font-medium">Loading chats...</span>
                        </div>
                      ) : Array.isArray(sessions) && sessions.length > 0 ? (
                        <div className="space-y-2">
                          {(sessions as any[]).map((session: any) => (
                            <ChatSessionItem
                              key={session.id}
                              session={session}
                              isSelected={selectedSession === session.id}
                              onSelect={() => {
                                if (messagesLoading && selectedSession === session.id) {
                                  // Don't close if already loading this session
                                  return
                                }
                                setSelectedSession(session.id)
                                setHistoryDropdownOpen(false)
                              }}
                              onDelete={async () => {
                                if (confirm('Are you sure you want to delete this chat?')) {
                                  try {
                                    await chatApi.deleteSession(session.id)
                                    queryClient.invalidateQueries({ queryKey: ['chat-sessions'] })
                                    if (selectedSession === session.id) {
                                      setSelectedSession(null)
                                    }
                                    toast.success('Chat deleted successfully')
                                  } catch (error: any) {
                                    toast.error(error.response?.data?.detail || 'Failed to delete chat')
                                  }
                                }
                              }}
                              onRename={async (newTitle: string) => {
                                try {
                                  await chatApi.updateSession(session.id, newTitle)
                                  queryClient.invalidateQueries({ queryKey: ['chat-sessions'] })
                                  toast.success('Chat renamed successfully')
                                } catch (error: any) {
                                  toast.error(error.response?.data?.detail || 'Failed to rename chat')
                                }
                              }}
                            />
                          ))}
                        </div>
                      ) : (
                        <div className="py-12 text-center">
                          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-white/5">
                            <svg className="h-6 w-6 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
                            </svg>
                          </div>
                          <p className="text-sm font-medium text-slate-400">No chats yet</p>
                          <p className="mt-1 text-xs text-slate-500">Start a new conversation to begin</p>
                        </div>
                      )}
                    </div>
                  </div>
                </>
              )}
              </div>
            </div>

            {/* Enhanced Title - Center */}
            <h1 className="text-xl font-black tracking-[0.3rem] bg-gradient-to-r from-cyan-300 via-emerald-300 to-cyan-300 bg-clip-text text-transparent sm:text-2xl">SCHOLARIO</h1>

            {/* Enhanced New Chat Button - Right */}
            <button
              onClick={handleNewChat}
              disabled={createSessionMutation.isPending}
              className="rounded-xl border border-cyan-300/30 bg-gradient-to-r from-cyan-500 via-emerald-500 to-cyan-500 px-5 py-2.5 text-sm font-semibold text-white shadow-[0_10px_35px_rgb(34_197_94/0.40)] transition-all duration-300 hover:scale-105 hover:shadow-[0_15px_45px_rgb(34_197_94/0.50)] focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300 disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:scale-100"
            >
              {createSessionMutation.isPending ? (
                <span className="flex items-center gap-2">
                  <div className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                  <span className="hidden sm:inline">Creating...</span>
                </span>
              ) : (
                <>
              <span className="hidden sm:inline">New Chat</span>
              <span className="sm:hidden">+</span>
                </>
              )}
            </button>
          </div>
        </header>

        <main className="relative flex flex-1 px-2 pb-6 pt-4 sm:px-3 lg:px-4">
          <div className="flex w-full flex-col overflow-hidden rounded-3xl border border-white/10 bg-gradient-to-br from-white/5 to-white/10 shadow-2xl shadow-cyan-500/10 backdrop-blur-2xl">
        {/* Chat Area */}
        <div className="flex-1 flex flex-col min-w-0">
          {!selectedSession ? (
            <div className="flex-1 flex items-center justify-center">
              <div className="text-center text-slate-300">
                {showInitialLoader ? (
                  <div className="space-y-6">
                    <div className="mx-auto h-12 w-12 animate-spin rounded-full border-2 border-cyan-300 border-t-transparent" />
                    <p className="text-sm font-medium text-slate-400">Loading your conversations…</p>
                  </div>
                ) : (
                  <div className="space-y-6">
                    <div className="mx-auto flex h-20 w-20 items-center justify-center rounded-3xl bg-gradient-to-br from-cyan-500/20 to-emerald-500/20 backdrop-blur-xl shadow-2xl">
                      <svg className="h-10 w-10 text-cyan-300" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
                      </svg>
                    </div>
                    <h2 className="text-2xl font-black tracking-wide text-white">Welcome to SCHOLARIO</h2>
                    <p className="text-base text-slate-400">Start a new conversation to begin planning, teaching, or revising.</p>
                  </div>
                )}
              </div>
            </div>
          ) : (
            <>
              <div
                ref={chatContainerRef}
                className="flex-1 space-y-6 overflow-y-auto px-4 py-8 sm:px-8 lg:px-16"
              >
                {messagesLoading && (!Array.isArray(messages) || messages.length === 0) && !pendingUserMessage ? (
                  <div className="py-12 text-center">
                    <div className="mx-auto h-9 w-9 animate-spin rounded-full border-b-2 border-cyan-300" />
                  </div>
                ) : (
                  <>
                    {/* Render existing messages first */}
                    {Array.isArray(messages) && messages.length > 0 ? (
                      (messages as any[])
                        // Sort by created_at to ensure correct order (oldest first, newest last)
                        .sort((a: any, b: any) => {
                          const aTime = a.created_at ? new Date(a.created_at).getTime() : 0
                          const bTime = b.created_at ? new Date(b.created_at).getTime() : 0
                          return aTime - bTime
                        })
                        .filter((msg: any, index: number, self: any[]) => {
                          // Remove duplicates by ID (keep first occurrence)
                          const firstIndex = self.findIndex((m: any) => m.id === msg.id)
                          if (firstIndex !== index) {
                            return false
                          }
                          // Hide user message if it matches pending message (pending message is shown separately)
                          if (pendingUserMessage && msg.role === 'user' && msg.content === pendingUserMessage) {
                            return false
                          }
                          // Filter out stopped user messages
                          if (msg.role === 'user' && stoppedUserMessageIds.has(msg.id)) {
                            return false
                          }
                          // Filter out assistant messages that come after stopped user messages
                          if (msg.role === 'assistant') {
                            // Find the previous user message
                            const previousUserMessage = [...self]
                              .slice(0, index)
                              .reverse()
                              .find((m: any) => m.role === 'user')
                            
                            // If the previous user message was stopped, hide this assistant message
                            if (previousUserMessage && stoppedUserMessageIds.has(previousUserMessage.id)) {
                              return false
                            }
                          }
                          // Don't filter out messages that are being regenerated (we want to show thinking status)
                          if (regeneratingAssistantId === msg.id) {
                            return true
                          }
                          // Filter out disabled messages
                          return !disabledMessageIds.has(msg.id)
                        })
                        .map((msg: any) => (
                    <div
                      key={msg.id}
                      className={`flex gap-4 ${
                        msg.role === 'user' ? 'justify-end' : 'justify-start'
                      }`}
                    >
                      {msg.role === 'assistant' && (
                        <div className="flex h-11 w-11 flex-shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-cyan-400 via-emerald-400 to-cyan-500 text-sm font-bold text-slate-900 shadow-lg shadow-cyan-500/30">
                          AI
                        </div>
                      )}
                      <div
                        className={`group max-w-3xl rounded-3xl px-6 py-5 transition-all duration-300 ${
                          msg.role === 'user'
                            ? 'border border-cyan-300/20 bg-gradient-to-br from-cyan-900/30 to-cyan-800/20 text-slate-100 shadow-[0_20px_40px_rgb(8_145_178/0.30)] backdrop-blur-xl hover:shadow-[0_25px_50px_rgb(8_145_178/0.35)]'
                            : 'border border-white/10 bg-gradient-to-br from-white/5 to-white/10 text-slate-100 shadow-[0_20px_40px_rgb(15_23_42/0.40)] backdrop-blur-xl hover:shadow-[0_25px_50px_rgb(15_23_42/0.45)]'
                        }`}
                      >
                        {regeneratingAssistantId === msg.id ? (
                          <div className="flex items-center gap-3 text-sm text-slate-300">
                            <div className="flex gap-1.5">
                              <span className="block h-2 w-2 animate-[bounce_1.2s_infinite] rounded-full bg-cyan-300" />
                              <span className="block h-2 w-2 animate-[bounce_1.2s_infinite_0.2s] rounded-full bg-cyan-300" />
                              <span className="block h-2 w-2 animate-[bounce_1.2s_infinite_0.4s] rounded-full bg-cyan-300" />
                            </div>
                            <span className="text-xs uppercase tracking-[0.3em] text-slate-300">
                              Re-thinking{generationStartTime ? ` • ${formatDuration(elapsedTime)}` : ''}
                            </span>
                          </div>
                        ) : editingMessageId === msg.id && msg.role === 'user' ? (
                          <div className="space-y-2">
                            <textarea
                              value={editingContent}
                              onChange={(e) => setEditingContent(e.target.value)}
                              className="w-full p-2 border rounded-lg text-gray-900 focus:outline-none focus:ring-2 focus:ring-[#10a37f]"
                              rows={3}
                            />
                            <div className="flex gap-2">
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.preventDefault()
                                  e.stopPropagation()
                                  handleSaveEdit()
                                }}
                                className="px-3 py-1.5 bg-[#10a37f] text-white rounded-lg text-sm font-medium hover:bg-[#0d8f6e] transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
                                disabled={!editingContent.trim() || isSavingEdit}
                              >
                                {isSavingEdit ? (
                                  <>
                                    <div className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                                    Saving...
                                  </>
                                ) : (
                                  'Save'
                                )}
                              </button>
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.preventDefault()
                                  e.stopPropagation()
                                  setEditingMessageId(null)
                                  setEditingContent('')
                                }}
                                className="px-3 py-1.5 bg-gray-200 text-gray-700 rounded-lg text-sm font-medium hover:bg-gray-300 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                                disabled={isSavingEdit}
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        ) : (
                          <>
                            {msg.role === 'assistant' ? (
                              <>
                                <div className="question-paper-content">
                                  <ReactMarkdown 
                                    className="prose prose-sm max-w-none prose-invert prose-headings:font-semibold prose-p:my-2 prose-ul:my-2 prose-ol:my-2 prose-li:my-1 prose-table:my-4 prose-th:border prose-th:border-slate-600 prose-th:px-3 prose-th:py-2 prose-td:border prose-td:border-slate-600 prose-td:px-3 prose-td:py-2"
                                    remarkPlugins={[remarkGfm, remarkMath]}
                                    rehypePlugins={[rehypeKatex]}
                                  components={{
                                    code({node, inline, className, children, ...props}: any) {
                                      const match = /language-(\w+)/.exec(className || '')
                                      const language = match ? match[1] : ''
                                      const value = String(children).replace(/\n$/, '')
                                      
                                      return !inline ? (
                                        <CodeBlock language={language} value={value} />
                                      ) : (
                                        <code className="rounded bg-slate-700/50 px-1.5 py-0.5 text-sm font-mono text-cyan-300" {...props}>
                                          {children}
                                        </code>
                                      )
                                    },
                                    // Improve list styling for question papers
                                    ol({node, className, children, ...props}: any) {
                                      return (
                                        <ol className={`${className || ''} space-y-4 my-4 list-decimal list-outside ml-6`} style={{ listStyleType: 'decimal' }} {...props}>
                                          {children}
                                        </ol>
                                      )
                                    },
                                    ul({node, className, children, ...props}: any) {
                                      return (
                                        <ul className={`${className || ''} space-y-2 my-4 list-disc list-outside ml-6`} {...props}>
                                          {children}
                                        </ul>
                                      )
                                    },
                                    // Better list item styling for questions
                                    li({node, className, children, ...props}: any) {
                                      return (
                                        <li className={`${className || ''} mb-4 leading-relaxed`} style={{ display: 'list-item', marginLeft: '0.5rem' }} {...props}>
                                          {children}
                                        </li>
                                      )
                                    },
                                    // Improve paragraph spacing for question papers
                                    p({node, className, children, ...props}: any) {
                                      // Check if this is inside a list item (question options)
                                      const isInListItem = node?.parent?.tagName === 'li'
                                      // Check if paragraph starts with option letters (a-d or A-D)
                                      const text = String(children).trim()
                                      const isOption = /^[a-dA-D]\)/.test(text) || /^\([a-dA-D]\)/.test(text) || /^\*\*[A-D]\)/.test(text)
                                      
                                      if (isOption && isInListItem) {
                                        // Options should be on individual lines with proper indentation
                                        return (
                                          <p className={`${className || ''} my-1 ml-6 leading-relaxed block`} style={{ 
                                            marginTop: '0.5rem', 
                                            marginBottom: '0.5rem',
                                            display: 'block',
                                            lineHeight: '1.6'
                                          }} {...props}>
                                            {children}
                                          </p>
                                        )
                                      }
                                      
                                      // First paragraph in list item should be inline (question text)
                                      if (isInListItem) {
                                        const isFirstChild = !node?.previousSibling
                                        if (isFirstChild) {
                                          // Make first paragraph inline so it aligns with question number
                                          return (
                                            <span className={`${className || ''} leading-relaxed`} style={{ display: 'inline' }} {...props}>
                                              {children}
                                            </span>
                                          )
                                        }
                                      }
                                      
                                      return (
                                        <p className={`${className || ''} ${isInListItem ? 'my-2' : 'my-3'} leading-relaxed`} style={{ marginTop: isInListItem ? '0.5rem' : '0.75rem', marginBottom: isInListItem ? '0.5rem' : '0.75rem' }} {...props}>
                                          {children}
                                        </p>
                                      )
                                    },
                                    // Style headers for question papers
                                    h2({node, className, children, ...props}: any) {
                                      return (
                                        <h2 className={`${className || ''} text-xl font-bold mt-6 mb-4 pb-2 border-b border-slate-600`} {...props}>
                                          {children}
                                        </h2>
                                      )
                                    },
                                    h3({node, className, children, ...props}: any) {
                                      return (
                                        <h3 className={`${className || ''} text-lg font-semibold mt-4 mb-3`} {...props}>
                                          {children}
                                        </h3>
                                      )
                                    },
                                    // Custom anchor component for answer key button
                                    a({node, className, children, href, ...props}: any) {
                                      // Check if this is the answer key generation link
                                      if (href === '#generate-answer-key' || (typeof children === 'string' && children.includes('Generate Answer Key'))) {
                                        return (
                                          <button
                                            onClick={(e) => {
                                              e.preventDefault()
                                              // Send a message to generate answer key
                                              if (selectedSession && !isThinking) {
                                                const answerKeyMessage = 'Generate answer key for this question paper'
                                                // Set pending message for optimistic update
                                                setPendingUserMessage(answerKeyMessage)
                                                // Clear input
                                                setMessage('')
                                                // Scroll to bottom
                                                setTimeout(() => {
                                                  if (chatContainerRef.current) {
                                                    chatContainerRef.current.scrollTop = chatContainerRef.current.scrollHeight
                                                  }
                                                }, 0)
                                                // Start thinking status
                                                startGeneration()
                                                // Send the message directly
                                                sendMessageMutation.mutate({ messageText: answerKeyMessage })
                                              }
                                            }}
                                            disabled={isThinking || !selectedSession}
                                            className="mt-4 inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-cyan-500 via-emerald-500 to-cyan-500 px-6 py-3 text-base font-semibold text-white shadow-lg shadow-cyan-500/30 transition-all hover:scale-105 hover:shadow-xl hover:shadow-cyan-500/40 focus:outline-none focus:ring-2 focus:ring-cyan-300 disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:scale-100"
                                          >
                                            <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                                            </svg>
                                            {children}
                                          </button>
                                        )
                                      }
                                      // Default anchor behavior for other links
                                      return (
                                        <a href={href} className={`${className || ''} text-cyan-400 hover:text-cyan-300 underline`} {...props}>
                                          {children}
                                        </a>
                                      )
                                    }
                                  }}
                                >
                                  {msg.content}
                                </ReactMarkdown>
                                </div>
                                {responseTimes[msg.id] !== undefined && (
                                  <p className="mt-3 text-xs uppercase tracking-[0.25em] text-slate-400">
                                    Response time: {formatDuration(responseTimes[msg.id])}
                                  </p>
                                )}
                                
                                {/* References section like ChatGPT */}
                                {msg.message_metadata && msg.message_metadata.sources && msg.message_metadata.sources.length > 0 && (
                                  <ReferencesSection sources={msg.message_metadata.sources} />
                                )}
                                
                                {/* No selection buttons needed - pure chat interface */}
                              </>
                            ) : (
                              <p className="whitespace-pre-wrap text-slate-100">{msg.content}</p>
                            )}
                            {msg.role === 'user' && (
                              <div className="mt-4 flex gap-3 opacity-0 transition-opacity duration-300 group-hover:opacity-100">
                                <button
                                  onClick={() => handleEditMessage(msg.id, msg.content)}
                                  className="rounded-lg border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-medium text-cyan-300 transition-all duration-300 hover:border-cyan-300/30 hover:bg-cyan-500/10 hover:text-cyan-200 hover:scale-105"
                                >
                                  Edit
                                </button>
                              </div>
                            )}
                            {msg.role === 'assistant' && regeneratingAssistantId !== msg.id && (
                              <div className="mt-4 flex gap-2 opacity-0 transition-opacity duration-300 group-hover:opacity-100">
                                <button
                                  onClick={() => {
                                    // Find the user message before this assistant message and regenerate
                                    const messageIndex = (messages as any[]).findIndex((m: any) => m.id === msg.id)
                                    if (messageIndex > 0) {
                                      const previousMessage = (messages as any[])[messageIndex - 1]
                                      if (previousMessage && previousMessage.role === 'user') {
                                        handleRegenerate(previousMessage.id)
                                      }
                                    }
                                  }}
                                  className="rounded-lg border border-white/10 bg-white/5 p-2 text-slate-300 transition-all duration-300 hover:border-cyan-300/30 hover:bg-cyan-500/10 hover:text-cyan-300 hover:scale-110"
                                  disabled={isThinking}
                                  aria-label="Regenerate response"
                                >
                                  <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v6h6M20 20v-6h-6M4 14a6 6 0 0110-4.472M20 10a6 6 0 01-10 4.472" />
                                  </svg>
                                </button>
                                <button
                                  onClick={async () => {
                                    try {
                                      await navigator.clipboard.writeText(msg.content)
                                      toast.success('Copied to clipboard')
                                    } catch (error) {
                                      toast.error('Failed to copy')
                                    }
                                  }}
                                  className="rounded-lg border border-white/10 bg-white/5 p-2 text-slate-300 transition-all duration-300 hover:border-emerald-300/30 hover:bg-emerald-500/10 hover:text-emerald-300 hover:scale-110"
                                  aria-label="Copy response"
                                >
                                  <svg className="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2M8 12h8a2 2 0 012 2v6a2 2 0 01-2 2H8a2 2 0 01-2-2v-6" />
                                  </svg>
                                </button>
                              </div>
                            )}
                          </>
                        )}
                      </div>
                      {msg.role === 'user' && (
                        <div className="flex h-11 w-11 flex-shrink-0 items-center justify-center rounded-full border-2 border-cyan-300/40 bg-gradient-to-br from-cyan-500/20 to-emerald-500/20 text-sm font-bold text-cyan-100 shadow-lg shadow-cyan-500/20">
                          U
                        </div>
                      )}
                    </div>
                  ))
                    ) : !pendingUserMessage ? (
                      <div className="flex h-full flex-col items-center justify-center px-4 text-center text-slate-400">
                    <div className="mb-8 flex h-24 w-24 items-center justify-center rounded-3xl bg-gradient-to-br from-cyan-400 via-emerald-400 to-cyan-500 text-3xl font-black text-slate-900 shadow-2xl shadow-cyan-500/30">
                      AI
                    </div>
                    <h2 className="mb-4 text-3xl font-black text-white">Welcome to SCHOLARIO</h2>
                    <p className="mb-10 max-w-md text-base leading-relaxed text-slate-300">
                      Ask me anything about NCERT syllabus from Classes 1-12. I'm grounded in official NCERT textbooks and ready to help!
                    </p>
                    <div className="grid max-w-2xl gap-4 sm:grid-cols-2">
                      <button
                        onClick={() => setMessage("Explain photosynthesis")}
                        className="group rounded-2xl border border-white/10 bg-gradient-to-br from-white/5 to-white/10 p-5 text-left backdrop-blur-xl transition-all duration-300 hover:scale-105 hover:border-cyan-300/30 hover:bg-white/15 hover:shadow-xl hover:shadow-cyan-500/20"
                      >
                        <div className="mb-2 flex items-center gap-2">
                          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-cyan-500 to-emerald-500">
                            <svg className="h-4 w-4 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
                            </svg>
                          </div>
                          <div className="text-sm font-semibold text-cyan-300">Science</div>
                        </div>
                        <div className="text-sm text-slate-300">Explain photosynthesis</div>
                      </button>
                      <button
                        onClick={() => setMessage("What is the Pythagoras theorem?")}
                        className="group rounded-2xl border border-white/10 bg-gradient-to-br from-white/5 to-white/10 p-5 text-left backdrop-blur-xl transition-all duration-300 hover:scale-105 hover:border-emerald-300/30 hover:bg-white/15 hover:shadow-xl hover:shadow-emerald-500/20"
                      >
                        <div className="mb-2 flex items-center gap-2">
                          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-emerald-500 to-purple-500">
                            <svg className="h-4 w-4 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 7h6m0 10v-3m-3 3h.01M9 17h.01M9 14h.01M12 14h.01M15 11h.01M12 11h.01M9 11h.01M7 21h10a2 2 0 002-2V5a2 2 0 00-2-2H7a2 2 0 00-2 2v14a2 2 0 002 2z" />
                            </svg>
                          </div>
                          <div className="text-sm font-semibold text-emerald-300">Mathematics</div>
                        </div>
                        <div className="text-sm text-slate-300">What is the Pythagoras theorem?</div>
                      </button>
                      <button
                        onClick={() => setMessage("Explain the French Revolution")}
                        className="group rounded-2xl border border-white/10 bg-gradient-to-br from-white/5 to-white/10 p-5 text-left backdrop-blur-xl transition-all duration-300 hover:scale-105 hover:border-cyan-300/30 hover:bg-white/15 hover:shadow-xl hover:shadow-cyan-500/20"
                      >
                        <div className="mb-2 flex items-center gap-2">
                          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-cyan-500 to-emerald-500">
                            <svg className="h-4 w-4 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253" />
                            </svg>
                          </div>
                          <div className="text-sm font-semibold text-cyan-300">History</div>
                        </div>
                        <div className="text-sm text-slate-300">Explain the French Revolution</div>
                      </button>
                      <button
                        onClick={() => setMessage("What are the major rivers of India?")}
                        className="group rounded-2xl border border-white/10 bg-gradient-to-br from-white/5 to-white/10 p-5 text-left backdrop-blur-xl transition-all duration-300 hover:scale-105 hover:border-emerald-300/30 hover:bg-white/15 hover:shadow-xl hover:shadow-emerald-500/20"
                      >
                        <div className="mb-2 flex items-center gap-2">
                          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-emerald-500 to-purple-500">
                            <svg className="h-4 w-4 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3.055 11H5a2 2 0 012 2v1a2 2 0 002 2 2 2 0 012 2v2.945M8 3.935V5.5A2.5 2.5 0 0010.5 8h.5a2 2 0 012 2 2 2 0 104 0 2 2 0 012-2h1.064M15 20.488V18a2 2 0 012-2h3.064M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                            </svg>
                          </div>
                          <div className="text-sm font-semibold text-emerald-300">Geography</div>
                        </div>
                        <div className="text-sm text-slate-300">Major rivers of India?</div>
                      </button>
                    </div>
                      </div>
                    ) : null}
                    {/* Show pending user message at the bottom (after all existing messages) */}
                    {pendingUserMessage && (
                      <>
                        <div className="flex gap-4 justify-end">
                          <div className="group max-w-3xl rounded-3xl px-6 py-5 border border-cyan-300/20 bg-gradient-to-br from-cyan-900/30 to-cyan-800/20 text-slate-100 shadow-[0_20px_40px_rgb(8_145_178/0.30)] backdrop-blur-xl">
                            <p className="whitespace-pre-wrap">{pendingUserMessage}</p>
                          </div>
                          <div className="flex h-11 w-11 flex-shrink-0 items-center justify-center rounded-full border-2 border-cyan-300/40 bg-gradient-to-br from-cyan-500/20 to-emerald-500/20 text-sm font-bold text-cyan-100 shadow-lg shadow-cyan-500/20">
                            U
                          </div>
                        </div>
                        {/* Show thinking indicator right after user message */}
                        {isThinking && !regeneratingAssistantId && !isStopped && (
                          <div className="flex justify-start gap-4">
                            <div className="flex h-11 w-11 flex-shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-cyan-400 via-emerald-400 to-cyan-500 text-sm font-bold text-slate-900 shadow-lg shadow-cyan-500/30">
                              AI
                            </div>
                            <div className="rounded-3xl border border-white/10 bg-gradient-to-br from-white/5 to-white/10 px-6 py-4 text-sm text-slate-200 shadow-[0_20px_45px_rgb(15_23_42/0.50)] backdrop-blur-xl">
                              <div className="flex items-center gap-3">
                                <div className="flex gap-1.5">
                                  <span className="block h-2.5 w-2.5 animate-[bounce_1.2s_infinite] rounded-full bg-gradient-to-r from-cyan-300 to-emerald-300" />
                                  <span className="block h-2.5 w-2.5 animate-[bounce_1.2s_infinite_0.2s] rounded-full bg-gradient-to-r from-cyan-300 to-emerald-300" />
                                  <span className="block h-2.5 w-2.5 animate-[bounce_1.2s_infinite_0.4s] rounded-full bg-gradient-to-r from-cyan-300 to-emerald-300" />
                                </div>
                                <span className="text-xs font-medium uppercase tracking-[0.3em] text-slate-300">
                                  Thinking{generationStartTime ? ` • ${formatDuration(elapsedTime)}` : ''}
                                </span>
                              </div>
                            </div>
                          </div>
                        )}
                      </>
                    )}
                  </>
                )}
                {/* Show thinking indicator at bottom only if there's no pending message (pending message has its own thinking indicator) */}
                {(isThinking || messagesFetching) && !regeneratingAssistantId && !pendingUserMessage && !isStopped && (
                  <div className="flex justify-start gap-4">
                    <div className="flex h-11 w-11 flex-shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-cyan-400 via-emerald-400 to-cyan-500 text-sm font-bold text-slate-900 shadow-lg shadow-cyan-500/30">
                      AI
                    </div>
                    <div className="rounded-3xl border border-white/10 bg-gradient-to-br from-white/5 to-white/10 px-6 py-4 text-sm text-slate-200 shadow-[0_20px_45px_rgb(15_23_42/0.50)] backdrop-blur-xl">
                      <div className="flex items-center gap-3">
                        <div className="flex gap-1.5">
                          <span className="block h-2.5 w-2.5 animate-[bounce_1.2s_infinite] rounded-full bg-gradient-to-r from-cyan-300 to-emerald-300" />
                          <span className="block h-2.5 w-2.5 animate-[bounce_1.2s_infinite_0.2s] rounded-full bg-gradient-to-r from-cyan-300 to-emerald-300" />
                          <span className="block h-2.5 w-2.5 animate-[bounce_1.2s_infinite_0.4s] rounded-full bg-gradient-to-r from-cyan-300 to-emerald-300" />
                        </div>
                        <span className="text-xs font-medium uppercase tracking-[0.3em] text-slate-300">
                          Thinking{generationStartTime ? ` • ${formatDuration(elapsedTime)}` : ''}
                        </span>
                      </div>
                    </div>
                  </div>
                )}
                <div ref={messagesEndRef} />
              </div>

              {/* Enhanced Input Area */}
              <div className="border-t border-white/10 bg-gradient-to-b from-white/5 to-white/10 backdrop-blur-xl px-4 py-5 sm:px-6 lg:px-12">
                <div className="mx-auto w-full max-w-5xl">
                  <div className="flex items-end gap-3">
                    <div className="relative flex-1">
                      <textarea
                        ref={textareaRef}
                        value={message}
                        onChange={(e) => setMessage(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' && !e.shiftKey) {
                            e.preventDefault()
                            handleSendMessage()
                          }
                        }}
                        placeholder="Ask anything about NCERT syllabus..."
                        className="w-full resize-none rounded-2xl border border-white/10 bg-white/10 px-5 py-4 pr-16 text-sm text-white placeholder:text-slate-400 shadow-[0_20px_50px_rgb(15_23_42/0.40)] transition-all duration-300 focus:outline-none focus:border-cyan-300/40 focus:ring-2 focus:ring-cyan-300/30 focus:bg-white/15"
                        rows={1}
                        disabled={isThinking}
                      />
                      {message.trim() && (
                        <button
                          onClick={handleSendMessage}
                          className="absolute bottom-3 right-3 rounded-xl bg-gradient-to-r from-cyan-500 via-emerald-500 to-cyan-500 p-2.5 text-white shadow-[0_10px_30px_rgb(34_197_94/0.40)] transition-all duration-300 hover:scale-110 hover:shadow-[0_15px_40px_rgb(34_197_94/0.50)] focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300"
                        >
                          <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
                          </svg>
                        </button>
                      )}
                    </div>
                    {isThinking && (
                      <button
                        onClick={handleStopGeneration}
                        className="rounded-2xl border border-red-400/30 bg-gradient-to-r from-red-500 to-red-600 px-6 py-3.5 text-sm font-semibold text-white shadow-[0_12px_35px_rgb(239_68_68/0.40)] transition-all duration-300 hover:scale-105 hover:shadow-[0_15px_40px_rgb(239_68_68/0.50)] focus:outline-none focus-visible:ring-2 focus-visible:ring-red-400"
                      >
                        Stop
                      </button>
                    )}
                  </div>
                  <p className="mt-4 text-center text-xs font-medium uppercase tracking-[0.35em] text-slate-400">
                    Press Enter to send • Shift + Enter for new line
                  </p>
                </div>
              </div>
            </>
          )}
        </div>
          </div>
        </main>
      </div>
    </div>
    </ErrorBoundary>
  )
}

export default Home
