import { useState } from 'react'
import { CalendarDays, Check, ChevronRight, MapPin, ShieldCheck } from 'lucide-react'

const steps = [
  {
    eyebrow: '01 / 03',
    title: 'Check in with one tap',
    description: 'See today’s attendance at a glance and check in when you’re ready.',
    icon: MapPin,
    art: (
      <div className="onboarding-attendance-card">
        <span className="onboarding-status"><i /> In office</span>
        <strong>Checked in 09:30 IST</strong>
        <span className="onboarding-today">Today <b>02:14</b></span>
      </div>
    ),
  },
  {
    eyebrow: '02 / 03',
    title: 'Leave and WFH in under a minute',
    description: 'See your balance before you apply. Your manager approves and you get notified.',
    icon: CalendarDays,
    art: (
      <div className="onboarding-calendar-card">
        <div className="onboarding-calendar-head"><CalendarDays size={20} /> December <span>›</span></div>
        <div className="onboarding-calendar-days" aria-hidden="true">
          {['7', '8', '9', '10', '11', '12', '13'].map((day) => <span key={day}>{day}</span>)}
        </div>
        <div className="onboarding-approved"><Check size={16} /> Privilege leave approved <b>10 days</b></div>
      </div>
    ),
  },
  {
    eyebrow: '03 / 03',
    title: 'Your location stays yours',
    description: 'Location is checked with your consent while you’re checked in and the app is open. Checks stop after check-out.',
    icon: ShieldCheck,
    art: (
      <div className="onboarding-privacy-card">
        <div className="onboarding-shield"><ShieldCheck size={38} /></div>
        <strong>Consent-based checks</strong>
        <span>Only while checked in and the app is open</span>
        <span className="onboarding-status"><i /> Stops after check-out</span>
      </div>
    ),
  },
]

export default function Onboarding({ onComplete }) {
  const [activeStep, setActiveStep] = useState(0)
  const step = steps[activeStep]
  const Icon = step.icon

  const next = () => {
    if (activeStep === steps.length - 1) onComplete()
    else setActiveStep((current) => current + 1)
  }

  return (
    <main className="onboarding-screen">
      <div className="onboarding-hero-background" aria-hidden="true">
        <div className="onboarding-dot-grid" />
        <div className={`onboarding-illustration onboarding-illustration-${activeStep + 1}`}>
          <div className="onboarding-orbit"><Icon size={28} /></div>
          {step.art}
        </div>
      </div>
      <button type="button" className="onboarding-skip" onClick={onComplete}>Skip</button>
      <section className="onboarding-sheet" aria-live="polite">
        <div className="onboarding-eyebrow">{step.eyebrow} <span>VENXR PEOPLE</span></div>
        <h1>{step.title}</h1>
        <p>{step.description}</p>
        <div className="onboarding-controls">
          <div className="onboarding-page-dots" aria-label={`Page ${activeStep + 1} of ${steps.length}`}>
            {steps.map((item, index) => (
              <span key={item.eyebrow} className={index === activeStep ? 'active' : ''} />
            ))}
          </div>
          <button type="button" className="onboarding-next" onClick={next}>
            {activeStep === steps.length - 1 ? 'Get started' : 'Next'}
            {activeStep === steps.length - 1 ? <Check size={19} /> : <ChevronRight size={19} />}
          </button>
        </div>
      </section>
      <div className="onboarding-home-indicator" aria-hidden="true" />
    </main>
  )
}
