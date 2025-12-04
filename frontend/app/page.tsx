'use client'

import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useState, useEffect } from 'react'

export default function LandingPage() {
  const router = useRouter()
  const [scrolled, setScrolled] = useState(false)
  const [mousePosition, setMousePosition] = useState({ x: 0, y: 0 })

  useEffect(() => {
    const handleScroll = () => {
      setScrolled(window.scrollY > 50)
    }
    window.addEventListener('scroll', handleScroll)
    return () => window.removeEventListener('scroll', handleScroll)
  }, [])

  useEffect(() => {
    const handleMouseMove = (e: MouseEvent) => {
      setMousePosition({ x: e.clientX, y: e.clientY })
    }
    window.addEventListener('mousemove', handleMouseMove)
    return () => window.removeEventListener('mousemove', handleMouseMove)
  }, [])

  return (
    <div className="relative min-h-screen w-full overflow-hidden bg-gradient-to-br from-slate-950 via-slate-900 to-slate-950 text-white">
      {/* Enhanced Animated Background */}
      <div className="fixed inset-0 z-0">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_20%_50%,_rgba(56,189,248,0.15),_transparent_50%)] animate-pulse" />
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_80%_20%,_rgba(34,197,94,0.12),_transparent_50%)]" />
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_40%_80%,_rgba(168,85,247,0.08),_transparent_60%)]" />
        <div className="absolute inset-0 bg-[url('data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iNjAiIGhlaWdodD0iNjAiIHhtbG5zPSJodHRwOi8vd3d3LnczLm9yZy8yMDAwL3N2ZyI+PGRlZnM+PHBhdHRlcm4gaWQ9ImdyaWQiIHdpZHRoPSI2MCIgaGVpZ2h0PSI2MCIgcGF0dGVyblVuaXRzPSJ1c2VyU3BhY2VPblVzZSI+PHBhdGggZD0iTSAxMCAwIEwgMCAwIDAgMTAiIGZpbGw9Im5vbmUiIHN0cm9rZT0icmdiYSgyNTUsMjU1LDI1NSwwLjAzKSIgc3Ryb2tlLXdpZHRoPSIxIi8+PC9wYXR0ZXJuPjwvZGVmcz48cmVjdCB3aWR0aD0iMTAwJSIgaGVpZ2h0PSIxMDAlIiBmaWxsPSJ1cmwoI2dyaWQpIi8+PC9zdmc+')] opacity-30" />
        
        {/* Interactive cursor glow effect */}
        <div 
          className="pointer-events-none absolute h-96 w-96 -translate-x-1/2 -translate-y-1/2 rounded-full bg-gradient-to-r from-cyan-500/20 via-emerald-500/20 to-purple-500/20 blur-3xl transition-opacity duration-300"
          style={{
            left: `${mousePosition.x}px`,
            top: `${mousePosition.y}px`,
            opacity: scrolled ? 0.3 : 0.5
          }}
        />
      </div>

      {/* Enhanced Header */}
      <header className={`fixed left-0 right-0 top-0 z-50 transition-all duration-500 ${scrolled ? 'bg-slate-900/90 backdrop-blur-2xl shadow-2xl shadow-cyan-500/10 border-b border-white/5' : 'bg-transparent'}`}>
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-5 lg:px-8">
          <div className="flex items-center gap-3 group cursor-pointer" onClick={() => router.push('/')}>
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-400 via-emerald-400 to-purple-400 shadow-lg shadow-cyan-500/50 transition-transform duration-300 group-hover:scale-110 group-hover:rotate-6">
              <svg className="h-6 w-6 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253" />
              </svg>
            </div>
            <span className="text-2xl font-black tracking-tight">
              <span className="bg-gradient-to-r from-cyan-300 via-emerald-300 to-purple-300 bg-clip-text text-transparent">Scholario</span>
            </span>
          </div>
          <Link
            href="/chat"
            className="group relative overflow-hidden rounded-full border border-cyan-300/30 bg-gradient-to-r from-cyan-500/90 via-emerald-500/90 to-cyan-500/90 px-7 py-3 text-sm font-semibold text-white shadow-lg shadow-cyan-500/30 transition-all duration-300 hover:scale-105 hover:border-cyan-300/50 hover:shadow-xl hover:shadow-cyan-500/50"
          >
            <span className="relative z-10 flex items-center gap-2">
              Launch App
              <svg className="h-4 w-4 transition-transform group-hover:translate-x-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 7l5 5m0 0l-5 5m5-5H6" />
              </svg>
            </span>
            <div className="absolute inset-0 -z-0 bg-gradient-to-r from-cyan-400 via-emerald-400 to-cyan-400 opacity-0 transition-opacity duration-300 group-hover:opacity-100" />
          </Link>
        </div>
      </header>

      <div className="relative z-10">
        {/* Enhanced Hero Section */}
        <section className="px-6 pb-20 pt-32 lg:px-8 lg:pb-32 lg:pt-40">
          <div className="mx-auto max-w-7xl">
            <div className="text-center">
              {/* Premium Badge */}
              <div className="mb-8 inline-flex animate-pulse items-center gap-2 rounded-full border border-cyan-300/30 bg-gradient-to-r from-cyan-500/10 via-emerald-500/10 to-purple-500/10 px-6 py-2.5 text-sm font-medium backdrop-blur-xl shadow-lg">
                <div className="flex h-5 w-5 items-center justify-center">
                  <div className="absolute h-5 w-5 animate-ping rounded-full bg-cyan-400 opacity-75" />
                  <div className="relative h-3 w-3 rounded-full bg-gradient-to-r from-cyan-400 to-emerald-400" />
                </div>
                <span className="bg-gradient-to-r from-cyan-300 via-emerald-300 to-purple-300 bg-clip-text text-transparent">
                  Powered by Advanced AI • Trusted by 10,000+ Users
                </span>
              </div>

              {/* Enhanced Main Heading */}
              <h1 className="mb-6 text-6xl font-black leading-[1.1] tracking-tight sm:text-7xl lg:text-8xl">
                <span className="inline-block bg-gradient-to-r from-white via-slate-100 to-slate-200 bg-clip-text text-transparent drop-shadow-lg">
                  Master NCERT
                </span>
                <br />
                <span className="inline-block bg-gradient-to-r from-cyan-400 via-emerald-400 to-purple-400 bg-clip-text text-transparent drop-shadow-2xl">
                  with AI Excellence
                </span>
              </h1>

              {/* Enhanced Subheading */}
              <p className="mx-auto mb-12 max-w-3xl text-xl leading-relaxed text-slate-300 sm:text-2xl">
                Your intelligent companion for <span className="font-semibold text-cyan-300">Classes 1-12</span>.
                <br className="hidden sm:block" />
                Get instant answers, generate papers, and accelerate learning with <span className="font-semibold text-emerald-300">Scholario</span>.
              </p>

              {/* Enhanced CTA Buttons */}
              <div className="flex flex-col items-center justify-center gap-4 sm:flex-row sm:gap-6">
                <button
                  onClick={() => router.push('/chat')}
                  className="group relative w-full overflow-hidden rounded-2xl bg-gradient-to-r from-cyan-500 via-emerald-500 to-cyan-500 px-12 py-6 text-lg font-bold text-white shadow-2xl shadow-cyan-500/40 transition-all duration-300 hover:scale-105 hover:shadow-cyan-500/60 sm:w-auto"
                >
                  <span className="relative z-10 flex items-center justify-center gap-3">
                    Start Learning Free
                    <svg className="h-5 w-5 transition-transform group-hover:translate-x-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M13 7l5 5m0 0l-5 5m5-5H6" />
                    </svg>
                  </span>
                  <div className="absolute inset-0 -z-0 bg-gradient-to-r from-cyan-400 via-emerald-400 to-cyan-400 opacity-0 transition-opacity duration-300 group-hover:opacity-100" />
                </button>
                <a
                  href="#features"
                  className="group w-full rounded-2xl border-2 border-white/20 bg-white/5 px-12 py-6 text-lg font-bold text-white backdrop-blur-xl transition-all duration-300 hover:border-white/40 hover:bg-white/10 hover:scale-105 sm:w-auto"
                >
                  <span className="flex items-center justify-center gap-2">
                    Explore Features
                    <svg className="h-5 w-5 transition-transform group-hover:rotate-90" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M13 5l7 7-7 7M5 5l7 7-7 7" />
                    </svg>
                  </span>
                </a>
              </div>

              {/* Enhanced Stats */}
              <div className="mx-auto mt-24 grid max-w-5xl grid-cols-1 gap-6 sm:grid-cols-3">
                {[
                  { 
                    value: '1-12', 
                    label: 'NCERT Classes', 
                    gradient: 'from-cyan-400 to-emerald-400',
                    icon: (
                      <svg className="h-8 w-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253" />
                      </svg>
                    )
                  },
                  { 
                    value: '10K+', 
                    label: 'Active Users', 
                    gradient: 'from-emerald-400 to-purple-400',
                    icon: (
                      <svg className="h-8 w-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z" />
                      </svg>
                    )
                  },
                  { 
                    value: '24/7', 
                    label: 'AI Support', 
                    gradient: 'from-purple-400 to-cyan-400',
                    icon: (
                      <svg className="h-8 w-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
                      </svg>
                    )
                  },
                ].map((stat, idx) => (
                  <div
                    key={idx}
                    className="group relative overflow-hidden rounded-3xl border border-white/10 bg-white/5 p-8 backdrop-blur-xl transition-all duration-300 hover:scale-105 hover:border-white/20 hover:bg-white/10 hover:shadow-2xl hover:shadow-cyan-500/20"
                  >
                    <div className="absolute inset-0 bg-gradient-to-br from-cyan-500/10 to-emerald-500/10 opacity-0 transition-opacity duration-300 group-hover:opacity-100" />
                    <div className={`relative mb-4 inline-flex h-12 w-12 items-center justify-center rounded-xl bg-gradient-to-br ${stat.gradient} text-white`}>
                      {stat.icon}
                    </div>
                    <div className={`relative mb-2 bg-gradient-to-r ${stat.gradient} bg-clip-text text-5xl font-black text-transparent`}>
                      {stat.value}
                    </div>
                    <div className="relative text-sm font-semibold text-slate-300">{stat.label}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* Enhanced Features Section */}
        <section id="features" className="px-6 py-20 lg:px-8 lg:py-32">
          <div className="mx-auto max-w-7xl">
            {/* Section Header */}
            <div className="mb-20 text-center">
              <div className="mb-4 inline-block rounded-full border border-emerald-300/30 bg-emerald-500/10 px-5 py-2 text-sm font-semibold text-emerald-300 backdrop-blur-xl shadow-lg">
                Features
              </div>
              <h2 className="mb-6 text-5xl font-black text-white lg:text-6xl">
                Everything You Need,
                <br />
                <span className="bg-gradient-to-r from-cyan-400 via-emerald-400 to-purple-400 bg-clip-text text-transparent">
                  In One Platform
                </span>
              </h2>
              <p className="mx-auto max-w-2xl text-xl text-slate-300">
                Comprehensive tools designed for modern NCERT learning and teaching
              </p>
            </div>

            {/* Enhanced Feature Grid */}
            <div className="grid gap-8 lg:grid-cols-3">
              {[
                {
                  icon: (
                    <svg className="h-7 w-7" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
                    </svg>
                  ),
                  title: 'Intelligent AI Chat',
                  description: 'Ask any NCERT question and get instant, contextual answers with precise chapter and page references from official textbooks.',
                  gradient: 'from-cyan-500 to-cyan-600',
                  hoverGradient: 'from-cyan-400 to-cyan-500',
                },
                {
                  icon: (
                    <svg className="h-7 w-7" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                    </svg>
                  ),
                  title: 'Smart Question Papers',
                  description: 'Generate custom question papers with MCQs and descriptive questions. Control difficulty, marks, and topics with precision.',
                  gradient: 'from-emerald-500 to-emerald-600',
                  hoverGradient: 'from-emerald-400 to-emerald-500',
                },
                {
                  icon: (
                    <svg className="h-7 w-7" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253" />
                    </svg>
                  ),
                  title: 'Dynamic Lesson Plans',
                  description: 'Create comprehensive, structured lesson plans for any NCERT chapter. Save hours of preparation time with AI assistance.',
                  gradient: 'from-purple-500 to-purple-600',
                  hoverGradient: 'from-purple-400 to-purple-500',
                },
                {
                  icon: (
                    <svg className="h-7 w-7" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-3 7h3m-3 4h3m-6-4h.01M9 16h.01" />
                    </svg>
                  ),
                  title: 'Practice Tests',
                  description: 'Access unlimited practice questions with instant feedback. Track progress and identify areas that need improvement.',
                  gradient: 'from-cyan-500 to-emerald-500',
                  hoverGradient: 'from-cyan-400 to-emerald-400',
                },
                {
                  icon: (
                    <svg className="h-7 w-7" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
                    </svg>
                  ),
                  title: 'Performance Analytics',
                  description: 'Detailed insights into learning patterns and progress. Data-driven recommendations for improvement.',
                  gradient: 'from-emerald-500 to-purple-500',
                  hoverGradient: 'from-emerald-400 to-purple-400',
                },
                {
                  icon: (
                    <svg className="h-7 w-7" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
                    </svg>
                  ),
                  title: '100% NCERT Accurate',
                  description: 'Every response backed by official NCERT textbooks. Verified content you can trust for academic excellence.',
                  gradient: 'from-purple-500 to-cyan-500',
                  hoverGradient: 'from-purple-400 to-cyan-400',
                },
              ].map((feature, idx) => (
                <div
                  key={idx}
                  className="group relative overflow-hidden rounded-3xl border border-white/10 bg-gradient-to-br from-white/5 to-white/10 p-8 backdrop-blur-xl transition-all duration-300 hover:scale-105 hover:border-white/20 hover:shadow-2xl hover:shadow-cyan-500/20"
                >
                  <div className={`absolute inset-0 bg-gradient-to-br ${feature.hoverGradient} opacity-0 transition-opacity duration-500 group-hover:opacity-10`} />
                  
                  <div className={`relative mb-5 inline-flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br ${feature.gradient} text-white shadow-lg transition-transform duration-300 group-hover:scale-110 group-hover:rotate-6`}>
                    {feature.icon}
                  </div>
                  
                  <h3 className="relative mb-3 text-2xl font-bold text-white">{feature.title}</h3>
                  <p className="relative leading-relaxed text-slate-300">{feature.description}</p>
                  
                  <div className="relative mt-6 flex items-center gap-2 text-sm font-semibold text-cyan-400 opacity-0 transition-opacity duration-300 group-hover:opacity-100">
                    Learn more
                    <svg className="h-4 w-4 transition-transform group-hover:translate-x-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                    </svg>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Enhanced How It Works */}
        <section className="px-6 py-20 lg:px-8 lg:py-32">
          <div className="mx-auto max-w-7xl">
            <div className="mb-20 text-center">
              <div className="mb-4 inline-block rounded-full border border-purple-300/30 bg-purple-500/10 px-5 py-2 text-sm font-semibold text-purple-300 backdrop-blur-xl shadow-lg">
                Simple Process
              </div>
              <h2 className="mb-6 text-5xl font-black text-white lg:text-6xl">
                Get Started in
                <br />
                <span className="bg-gradient-to-r from-cyan-400 via-emerald-400 to-purple-400 bg-clip-text text-transparent">
                  Three Easy Steps
                </span>
              </h2>
            </div>

            <div className="grid gap-8 lg:grid-cols-3 lg:gap-12">
              {[
                { step: '01', title: 'Launch Chat', description: 'Open the intelligent chat interface and start your learning journey instantly.', color: 'cyan' },
                { step: '02', title: 'Ask Questions', description: 'Type your NCERT question or select from pre-built templates and tools.', color: 'emerald' },
                { step: '03', title: 'Get Results', description: 'Receive accurate, referenced answers or generated content in seconds.', color: 'purple' },
              ].map((item, idx) => (
                <div key={idx} className="relative">
                  {idx < 2 && (
                    <div className="absolute left-1/2 top-20 hidden h-0.5 w-full bg-gradient-to-r from-cyan-500/50 to-emerald-500/50 lg:block" />
                  )}
                  <div className="relative rounded-3xl border border-white/10 bg-gradient-to-br from-white/5 to-white/10 p-10 backdrop-blur-xl transition-all duration-300 hover:scale-105 hover:border-white/20 hover:shadow-2xl hover:shadow-cyan-500/20">
                    <div className={`mb-6 inline-flex h-20 w-20 items-center justify-center rounded-2xl bg-gradient-to-br from-${item.color}-500 to-${item.color}-600 text-3xl font-black text-white shadow-2xl shadow-${item.color}-500/50 transition-transform duration-300 hover:scale-110`}>
                      {item.step}
                    </div>
                    <h3 className="mb-4 text-3xl font-bold text-white">{item.title}</h3>
                    <p className="text-lg leading-relaxed text-slate-300">{item.description}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Enhanced Testimonial Section */}
        <section className="px-6 py-20 lg:px-8 lg:py-32">
          <div className="mx-auto max-w-7xl">
            <div className="overflow-hidden rounded-3xl border border-white/10 bg-gradient-to-br from-white/5 to-white/10 backdrop-blur-xl shadow-2xl">
              <div className="grid lg:grid-cols-2">
                <div className="p-12 lg:p-16">
                  <div className="mb-6 inline-block rounded-full border border-cyan-300/30 bg-cyan-500/10 px-5 py-2 text-sm font-semibold text-cyan-300 shadow-lg">
                    Why Scholario?
                  </div>
                  <h2 className="mb-8 text-4xl font-black leading-tight text-white lg:text-5xl">
                    Trusted by Students
                    <br />
                    <span className="bg-gradient-to-r from-cyan-400 to-emerald-400 bg-clip-text text-transparent">
                      & Teachers Nationwide
                    </span>
                  </h2>
                  
                  <div className="space-y-6">
                    {[
                      { icon: '✓', title: 'NCERT Verified', desc: 'Every answer backed by official textbooks' },
                      { icon: '✓', title: 'AI-Powered', desc: 'Advanced RAG technology for accuracy' },
                      { icon: '✓', title: 'Time Saving', desc: 'Generate papers in seconds, not hours' },
                      { icon: '✓', title: 'Always Available', desc: '24/7 personalized learning support' },
                    ].map((item, idx) => (
                      <div key={idx} className="flex items-start gap-4 transition-transform duration-300 hover:translate-x-2">
                        <div className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-cyan-500 to-emerald-500 text-white shadow-lg transition-transform duration-300 hover:scale-110">
                          {item.icon}
                        </div>
                        <div>
                          <h4 className="mb-1 text-lg font-bold text-white">{item.title}</h4>
                          <p className="text-slate-300">{item.desc}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="relative flex items-center justify-center bg-gradient-to-br from-cyan-500/10 to-emerald-500/10 p-12 lg:p-16">
                  <div className="absolute inset-0 bg-[url('data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iNjAiIGhlaWdodD0iNjAiIHhtbG5zPSJodHRwOi8vd3d3LnczLm9yZy8yMDAwL3N2ZyI+PGRlZnM+PHBhdHRlcm4gaWQ9ImdyaWQiIHdpZHRoPSI2MCIgaGVpZ2h0PSI2MCIgcGF0dGVyblVuaXRzPSJ1c2VyU3BhY2VPblVzZSI+PHBhdGggZD0iTSAxMCAwIEwgMCAwIDAgMTAiIGZpbGw9Im5vbmUiIHN0cm9rZT0icmdiYSgyNTUsMjU1LDI1NSwwLjA1KSIgc3Ryb2tlLXdpZHRoPSIxIi8+PC9wYXR0ZXJuPjwvZGVmcz48cmVjdCB3aWR0aD0iMTAwJSIgaGVpZ2h0PSIxMDAlIiBmaWxsPSJ1cmwoI2dyaWQpIi8+PC9zdmc+')] opacity-30" />
                  <div className="relative text-center">
                    <div className="mb-6 flex justify-center transition-transform duration-300 hover:scale-110">
                      <div className="flex h-20 w-20 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-500 to-emerald-500 text-white shadow-2xl">
                        <svg className="h-10 w-10" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253" />
                        </svg>
                      </div>
                    </div>
                    <div className="mb-4 text-6xl font-black text-white">10K+</div>
                    <div className="mb-2 text-xl font-bold text-white">Active Users</div>
                    <div className="text-slate-300">Empowering education across India</div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Enhanced Final CTA */}
        <section className="px-6 py-20 lg:px-8 lg:py-32">
          <div className="mx-auto max-w-5xl">
            <div className="relative overflow-hidden rounded-3xl border border-white/10 bg-gradient-to-br from-cyan-500/10 via-emerald-500/10 to-purple-500/10 p-12 text-center backdrop-blur-xl shadow-2xl lg:p-20">
              <div className="absolute inset-0 bg-[url('data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iNjAiIGhlaWdodD0iNjAiIHhtbG5zPSJodHRwOi8vd3d3LnczLm9yZy8yMDAwL3N2ZyI+PGRlZnM+PHBhdHRlcm4gaWQ9ImdyaWQiIHdpZHRoPSI2MCIgaGVpZ2h0PSI2MCIgcGF0dGVyblVuaXRzPSJ1c2VyU3BhY2VPblVzZSI+PHBhdGggZD0iTSAxMCAwIEwgMCAwIDAgMTAiIGZpbGw9Im5vbmUiIHN0cm9rZT0icmdiYSgyNTUsMjU1LDI1NSwwLjA1KSIgc3Ryb2tlLXdpZHRoPSIxIi8+PC9wYXR0ZXJuPjwvZGVmcz48cmVjdCB3aWR0aD0iMTAwJSIgaGVpZ2h0PSIxMDAlIiBmaWxsPSJ1cmwoI2dyaWQpIi8+PC9zdmc+')] opacity-20" />
              
              <div className="relative">
                <h2 className="mb-6 text-5xl font-black leading-tight text-white lg:text-6xl">
                  Ready to Transform
                  <br />
                  <span className="bg-gradient-to-r from-cyan-400 via-emerald-400 to-purple-400 bg-clip-text text-transparent">
                    Your Learning Journey?
                  </span>
                </h2>
                <p className="mx-auto mb-10 max-w-2xl text-xl text-slate-300">
                  Join thousands of students and teachers using <span className="font-semibold text-cyan-300">Scholario</span> to excel in NCERT education. Start for free today.
                </p>
                
                <button
                  onClick={() => router.push('/chat')}
                  className="group relative inline-flex overflow-hidden rounded-2xl bg-gradient-to-r from-cyan-500 via-emerald-500 to-purple-500 px-14 py-7 text-xl font-black text-white shadow-2xl shadow-cyan-500/50 transition-all duration-300 hover:scale-110 hover:shadow-cyan-500/70"
                >
                  <span className="relative z-10 flex items-center gap-3">
                    Get Started Free
                    <svg className="h-6 w-6 transition-transform group-hover:translate-x-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M13 7l5 5m0 0l-5 5m5-5H6" />
                    </svg>
                  </span>
                  <div className="absolute inset-0 -z-0 bg-gradient-to-r from-cyan-400 via-emerald-400 to-purple-400 opacity-0 transition-opacity duration-300 group-hover:opacity-100" />
                </button>
                
                <p className="mt-8 text-sm text-slate-400">No credit card required • Free forever • Instant access</p>
              </div>
            </div>
          </div>
        </section>

        {/* Enhanced Footer */}
        <footer className="border-t border-white/10 bg-slate-900/60 backdrop-blur-xl">
          <div className="mx-auto max-w-7xl px-6 py-16 lg:px-8">
            <div className="grid gap-12 sm:grid-cols-2 lg:grid-cols-4">
              <div className="lg:col-span-2">
                <div className="mb-4 flex items-center gap-3 group cursor-pointer" onClick={() => router.push('/')}>
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-400 via-emerald-400 to-purple-400 shadow-lg transition-transform duration-300 group-hover:scale-110 group-hover:rotate-6">
                    <svg className="h-6 w-6 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253" />
                    </svg>
                  </div>
                  <span className="text-2xl font-black text-white">Scholario</span>
                </div>
                <p className="max-w-md text-slate-400 leading-relaxed">
                  AI-powered NCERT learning platform for Classes 1-12. Making quality education accessible to every student and teacher across India.
                </p>
                <div className="mt-6 flex gap-4">
                  {['twitter', 'linkedin', 'github'].map((social) => (
                    <div key={social} className="flex h-11 w-11 cursor-pointer items-center justify-center rounded-full border border-white/10 bg-white/5 transition-all duration-300 hover:border-cyan-300/30 hover:bg-cyan-500/10 hover:scale-110">
                      <span className="text-xs font-bold uppercase text-slate-400">{social[0]}</span>
                    </div>
                  ))}
                </div>
              </div>
              
              <div>
                <h5 className="mb-4 text-sm font-bold uppercase tracking-wider text-slate-300">Product</h5>
                <ul className="space-y-3 text-sm">
                  {['Features', 'Pricing', 'FAQ', 'Support'].map((item) => (
                    <li key={item}>
                      <a href="#" className="text-slate-400 transition-colors duration-300 hover:text-cyan-300">{item}</a>
                    </li>
                  ))}
                </ul>
              </div>
              
              <div>
                <h5 className="mb-4 text-sm font-bold uppercase tracking-wider text-slate-300">Resources</h5>
                <ul className="space-y-3 text-sm">
                  {['Documentation', 'NCERT Books', 'Blog', 'Contact'].map((item) => (
                    <li key={item}>
                      <a href="#" className="text-slate-400 transition-colors duration-300 hover:text-cyan-300">{item}</a>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
            
            <div className="mt-12 border-t border-white/10 pt-8 text-center">
              <p className="text-sm text-slate-400">
                © 2025 <span className="font-semibold text-slate-300">Scholario</span>. All rights reserved. 
                <span className="mx-2">•</span>
                Powered by AI & NCERT Excellence
              </p>
            </div>
          </div>
        </footer>
      </div>
    </div>
  )
}
