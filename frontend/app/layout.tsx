import type { Metadata } from 'next'
import { Inter } from 'next/font/google'
import './globals.css'
import { Providers } from './providers'
import { Toaster } from 'react-hot-toast'
import ErrorBoundary from '@/components/ErrorBoundary'

const inter = Inter({ subsets: ['latin'] })

export const metadata: Metadata = {
  title: 'SCHOLARIO - Smart Learning & Teaching Assistant',
  description: 'AI-powered learning and teaching assistant for NCERT syllabus',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en">
      <body className={inter.className}>
        <ErrorBoundary>
        <Providers>
          {children}
          <Toaster position="top-right" />
        </Providers>
        </ErrorBoundary>
      </body>
    </html>
  )
}

