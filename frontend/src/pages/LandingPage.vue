<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { auth } from '../api'
import { homeFor } from '../dashboard/util'
import DoctorAvatar from '../components/DoctorAvatar.vue'

// Public home page: what Dr. Liam is, how it works, and the way in (Get help now / Join us).
const loggedIn = computed(() => !!auth.user)
const appLink = computed(() => homeFor(auth.user))
const appLabel = computed(() => (auth.user?.type === 'patient' ? 'Open my chat' : 'Open my dashboard'))
const helpLink = computed(() => (loggedIn.value ? appLink.value : '/login?next=/chat'))
const joinLink = '/login?mode=register'

const scrolled = ref(false)
const menuOpen = ref(false)
const onScroll = () => (scrolled.value = window.scrollY > 10)

// The hero doctor "talks" now and then.
const mood = ref('idle')
let moodTimer
onMounted(() => {
  window.addEventListener('scroll', onScroll, { passive: true })
  moodTimer = setInterval(() => {
    mood.value = 'talking'
    setTimeout(() => (mood.value = 'idle'), 1800)
  }, 5000)
})
onUnmounted(() => {
  window.removeEventListener('scroll', onScroll)
  clearInterval(moodTimer)
})

const ICONS = {
  chat: 'M4 4h16v12H8l-4 4zm4 5h8v2H8zm0-3h8v2H8z',
  calendar: 'M7 2v2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2h-2V2h-2v2H9V2zm-2 8h14v10H5zm2 2h4v4H7z',
  report: 'M6 2h9l5 5v15H6zm8 1.5V8h4.5M9 12h8v2H9zm0 4h8v2H9z',
  history: 'M13 3a9 9 0 1 1-8.5 12h2.2A7 7 0 1 0 6 9.3V12H1V7h2v2.3A9 9 0 0 1 13 3zm-1 5h2v5l4 2-1 1.7-5-2.7z',
  doctor: 'M12 2a5 5 0 1 1 0 10 5 5 0 0 1 0-10zm-8 20c0-4.4 3.6-8 8-8s8 3.6 8 8zM11 15h2v2h2v2h-2v2h-2v-2H9v-2h2z',
  shield: 'M12 2 4 5v6c0 5 3.4 9.6 8 11 4.6-1.4 8-6 8-11V5zm-1 13-4-4 1.4-1.4 2.6 2.6 5.6-5.6L18 8z',
  user: 'M12 2a5 5 0 1 1 0 10 5 5 0 0 1 0-10zm-8 20c0-4.4 3.6-8 8-8s8 3.6 8 8z',
  phone: 'M6.6 10.8a15.1 15.1 0 0 0 6.6 6.6l2.2-2.2c.3-.3.7-.4 1-.2 1.1.4 2.3.6 3.6.6.6 0 1 .4 1 1V20c0 .6-.4 1-1 1A17 17 0 0 1 3 4c0-.6.4-1 1-1h3.5c.6 0 1 .4 1 1 0 1.3.2 2.5.6 3.6.1.3 0 .7-.2 1z',
  arrow: 'M5 11h11.2l-4.6-4.6L13 5l7 7-7 7-1.4-1.4 4.6-4.6H5z',
  heart: 'M12 21s-7.5-4.6-9.6-9.2C.9 8.4 3 4.5 6.7 4.5c2.1 0 3.6 1.2 4.3 2.4h2c.7-1.2 2.2-2.4 4.3-2.4 3.7 0 5.8 3.9 4.3 7.3C19.5 16.4 12 21 12 21z',
  clock: 'M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20zm-1 5v6l5 3 1-1.7-4-2.3V7z',
  check: 'M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z',
}

const steps = [
  { icon: 'user', title: 'Create your free account', text: 'Join in a minute with your name, email and phone number.' },
  { icon: 'chat', title: 'Ask Dr. Liam', text: 'Describe your question in plain words and get a clear answer with its source.' },
  { icon: 'calendar', title: 'Book a doctor', text: 'Choose a doctor, then a free date and time, right inside the chat.' },
  { icon: 'heart', title: 'Stay on top of your care', text: 'Visits, chats and test reports stay together in your account.' },
]

const features = [
  { icon: 'chat', title: 'AI health assistant', text: 'Answers around the clock, grounded in documents your clinic has approved, never guesswork.' },
  { icon: 'calendar', title: 'Online appointments', text: 'See which doctors are free and book a slot without phone calls or waiting on hold.' },
  { icon: 'report', title: 'Test reports on file', text: 'Doctors attach lab results to your patient ID, so the right report is ready at your visit.' },
  { icon: 'history', title: 'Complete health history', text: 'Every conversation and appointment is saved, so you can pick up where you left off.' },
  { icon: 'doctor', title: 'Doctor workspace', text: 'Doctors set their own hours, follow today\'s timeline and open patient records in one click.' },
  { icon: 'shield', title: 'Private and secure', text: 'Role-based access, protected passwords and an audit trail of every record opened.' },
]

const roles = [
  { who: 'Patients', icon: 'heart', tone: 'teal', points: ['Chat with Dr. Liam any time', 'Book and cancel appointments', 'Your history in one place'] },
  { who: 'Doctors', icon: 'doctor', tone: 'blue', points: ['Set your consulting hours', 'Today\'s timeline at a glance', 'Upload and view test reports'] },
  { who: 'Clinic admins', icon: 'shield', tone: 'navy', points: ['Train the assistant with documents', 'Doctor, patient and appointment reports', 'Live security and activity log'] },
]
</script>

<template>
  <div class="landing">
    <!-- ---------- emergency strip ---------- -->
    <div class="strip">
      <div class="wrap strip-in">
        <span><svg viewBox="0 0 24 24" aria-hidden="true"><path :d="ICONS.clock" /></svg> AI assistant available 24/7</span>
        <span class="strip-em">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="ICONS.phone" /></svg>
          Emergency? Call <b>1122</b> · <b>911</b> · <b>112</b>
        </span>
      </div>
    </div>

    <!-- ---------- header ---------- -->
    <header :class="['nav', { scrolled }]">
      <div class="wrap nav-in">
        <RouterLink to="/" class="brand">
          <span class="logo"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z" /></svg></span>
          <span class="brand-text">Dr.<em>Liam</em><small>Health management</small></span>
        </RouterLink>
        <nav :class="['links', { open: menuOpen }]" @click="menuOpen = false">
          <a href="#how">How it works</a>
          <a href="#services">Services</a>
          <a href="#emergency">Emergency</a>
          <a href="#roles">For clinics</a>
        </nav>
        <div class="actions">
          <RouterLink :to="helpLink" class="btn primary">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="ICONS.chat" /></svg> Get help now
          </RouterLink>
          <RouterLink v-if="!loggedIn" :to="joinLink" class="btn outline">Join us</RouterLink>
          <RouterLink v-else :to="appLink" class="btn outline">{{ appLabel }}</RouterLink>
          <button class="burger" aria-label="Menu" @click="menuOpen = !menuOpen">
            <svg viewBox="0 0 24 24"><path d="M3 6h18v2H3zm0 5h18v2H3zm0 5h18v2H3z" /></svg>
          </button>
        </div>
      </div>
    </header>

    <!-- ---------- hero ---------- -->
    <section class="hero">
      <svg class="hero-bg" viewBox="0 0 1440 700" preserveAspectRatio="none" aria-hidden="true">
        <path d="M0 520 C 320 600 520 430 820 500 S 1260 640 1440 540 V 700 H 0 Z" fill="#ffffff" />
      </svg>
      <div class="wrap hero-in">
        <div class="hero-copy">
          <span class="eyebrow"><span class="dot"></span> Your complete health management system</span>
          <h1>Better care starts with <span class="hl">Dr. Liam</span></h1>
          <p class="lead">
            Get trusted health answers, book the right doctor and keep your reports and history in one secure place,
            for patients, doctors and clinic teams.
          </p>
          <div class="cta">
            <RouterLink :to="helpLink" class="btn primary lg">
              Get help now <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="ICONS.arrow" /></svg>
            </RouterLink>
            <RouterLink v-if="!loggedIn" :to="joinLink" class="btn outline lg">Join us, it's free</RouterLink>
            <RouterLink v-else :to="appLink" class="btn outline lg">{{ appLabel }}</RouterLink>
          </div>
          <ul class="checks">
            <li><svg viewBox="0 0 24 24"><path :d="ICONS.check" /></svg> Free to join</li>
            <li><svg viewBox="0 0 24 24"><path :d="ICONS.check" /></svg> Verified answers</li>
            <li><svg viewBox="0 0 24 24"><path :d="ICONS.check" /></svg> Instant booking</li>
          </ul>
        </div>

        <!-- illustration: the animated doctor with app cards -->
        <div class="hero-art" aria-hidden="true">
          <div class="halo"></div>
          <div class="plus p1">+</div>
          <div class="plus p2">+</div>
          <div class="doc-frame"><DoctorAvatar :mood="mood" /></div>
          <div class="card c1">
            <span class="ci teal"><svg viewBox="0 0 24 24"><path :d="ICONS.calendar" /></svg></span>
            <span><b>Appointment confirmed</b><small>Dr. Sara Khan · Mon, 10:30</small></span>
          </div>
          <div class="card c2">
            <span class="ci rose"><svg viewBox="0 0 24 24"><path :d="ICONS.heart" /></svg></span>
            <span class="ecg">
              <b>72 <small>bpm</small></b>
              <svg viewBox="0 0 120 30"><path d="M0 15h35l5-10 6 20 6-16 4 6h64" /></svg>
            </span>
          </div>
          <div class="card c3">
            <span class="ci blue"><svg viewBox="0 0 24 24"><path :d="ICONS.report" /></svg></span>
            <span><b>Blood test results</b><small>Added to your record</small></span>
          </div>
          <div class="card c4 bubble">Hi, I'm Dr. Liam. How can I help you today?</div>
        </div>
      </div>
    </section>

    <!-- ---------- highlights band ---------- -->
    <section class="wrap band-wrap">
      <div class="band">
        <div class="band-item"><b>24/7</b><span>Assistant available</span></div>
        <div class="band-item"><b>&lt; 1 min</b><span>To book a visit</span></div>
        <div class="band-item"><b>Verified</b><span>Answers with sources</span></div>
        <div class="band-item"><b>Secure</b><span>Records and reports</span></div>
      </div>
    </section>

    <!-- ---------- how it works ---------- -->
    <section id="how" class="section">
      <div class="wrap">
        <div class="head">
          <span class="kicker">How it works</span>
          <h2>From your first question to your next visit</h2>
          <p>Four simple steps. No phone queues, no paperwork.</p>
        </div>
        <div class="steps">
          <div v-for="(s, i) in steps" :key="s.title" class="step">
            <span class="step-ic"><svg viewBox="0 0 24 24"><path :d="ICONS[s.icon]" /></svg><i>{{ i + 1 }}</i></span>
            <h3>{{ s.title }}</h3>
            <p>{{ s.text }}</p>
          </div>
        </div>
      </div>
    </section>

    <!-- ---------- services ---------- -->
    <section id="services" class="section soft">
      <div class="wrap">
        <div class="head">
          <span class="kicker">Our services</span>
          <h2>Complete health management in one place</h2>
          <p>Everything patients and care teams need, working together.</p>
        </div>
        <div class="features">
          <div v-for="f in features" :key="f.title" class="feature">
            <span class="f-ic"><svg viewBox="0 0 24 24"><path :d="ICONS[f.icon]" /></svg></span>
            <h3>{{ f.title }}</h3>
            <p>{{ f.text }}</p>
          </div>
        </div>
      </div>
    </section>

    <!-- ---------- emergency ---------- -->
    <section id="emergency" class="section">
      <div class="wrap">
        <div class="emergency">
          <div class="em-art" aria-hidden="true">
            <svg viewBox="0 0 200 200">
              <circle cx="100" cy="100" r="90" class="em-ring" />
              <circle cx="100" cy="100" r="90" class="em-ring r2" />
              <circle cx="100" cy="100" r="70" fill="#fff1f1" />
              <path d="M88 62h24v26h26v24h-26v26H88v-26H62V88h26z" fill="#e5484d" />
            </svg>
          </div>
          <div class="em-copy">
            <span class="kicker coral">In an emergency</span>
            <h2>Call for help first. Dr. Liam supports you after.</h2>
            <p class="em-warn">
              <strong>Dr. Liam is not an emergency service.</strong> For chest pain, trouble breathing, heavy bleeding,
              signs of a stroke or if someone has collapsed, call your local emergency number right away.
            </p>
            <div class="em-numbers">
              <span><b>1122</b> Pakistan</span>
              <span><b>911</b> United States</span>
              <span><b>112</b> Europe</span>
            </div>
            <ul class="em-list">
              <li><svg viewBox="0 0 24 24"><path :d="ICONS.check" /></svg> Book the earliest free slot with an available doctor</li>
              <li><svg viewBox="0 0 24 24"><path :d="ICONS.check" /></svg> Keep test reports on file so your doctor sees them straight away</li>
              <li><svg viewBox="0 0 24 24"><path :d="ICONS.check" /></svg> Get clear answers to follow-up questions from verified documents</li>
            </ul>
          </div>
        </div>
      </div>
    </section>

    <!-- ---------- roles ---------- -->
    <section id="roles" class="section soft">
      <div class="wrap">
        <div class="head">
          <span class="kicker">One system, three ways in</span>
          <h2>Built for everyone in your clinic</h2>
          <p>Sign in once and Dr. Liam opens the right space: a chat for patients, and secure dashboards for doctors and admins.</p>
        </div>
        <div class="roles">
          <div v-for="r in roles" :key="r.who" :class="['role', r.tone]">
            <span class="r-ic"><svg viewBox="0 0 24 24"><path :d="ICONS[r.icon]" /></svg></span>
            <h3>{{ r.who }}</h3>
            <ul>
              <li v-for="p in r.points" :key="p"><svg viewBox="0 0 24 24"><path :d="ICONS.check" /></svg>{{ p }}</li>
            </ul>
          </div>
        </div>
      </div>
    </section>

    <!-- ---------- join ---------- -->
    <section class="section">
      <div class="wrap">
        <div class="join">
          <div class="join-avatar" aria-hidden="true"><DoctorAvatar mood="idle" /></div>
          <div class="join-copy">
            <h2>Take charge of your health today</h2>
            <p>Join Dr. Liam for free. It takes less than a minute, and help is there whenever you need it.</p>
          </div>
          <div class="join-cta">
            <RouterLink v-if="!loggedIn" :to="joinLink" class="btn white lg">Join us</RouterLink>
            <RouterLink v-else :to="appLink" class="btn white lg">{{ appLabel }}</RouterLink>
            <RouterLink :to="helpLink" class="btn ghost-white lg">Get help now</RouterLink>
          </div>
        </div>
      </div>
    </section>

    <!-- ---------- footer ---------- -->
    <footer class="footer">
      <div class="wrap foot-grid">
        <div>
          <span class="brand light">
            <span class="logo"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z" /></svg></span>
            <span class="brand-text">Dr.<em>Liam</em></span>
          </span>
          <p class="about">An AI-assisted health management system: trusted answers, online appointments and secure patient records.</p>
        </div>
        <div>
          <h4>Explore</h4>
          <a href="#how">How it works</a>
          <a href="#services">Services</a>
          <a href="#roles">For clinics</a>
        </div>
        <div>
          <h4>Get started</h4>
          <RouterLink :to="helpLink">Get help now</RouterLink>
          <RouterLink :to="loggedIn ? appLink : joinLink">{{ loggedIn ? appLabel : 'Join us' }}</RouterLink>
        </div>
        <div>
          <h4>Emergency</h4>
          <p class="em-foot">1122 · Pakistan<br />911 · United States<br />112 · Europe</p>
        </div>
      </div>
      <div class="wrap foot-bottom">
        <span>© {{ new Date().getFullYear() }} Dr. Liam</span>
        <span>For information only. Not a substitute for professional medical advice, diagnosis or treatment.</span>
      </div>
    </footer>
  </div>
</template>

<style scoped>
/* Light clinical theme, scoped to the home page. */
.landing {
  --navy: #0b2545;
  --ink: #1f3550;
  --body: #4a5d73;
  --muted: #6b7f95;
  --teal: #0d8a8a;
  --teal-dark: #0a6f70;
  --teal-soft: #e3f4f3;
  --mint: #f2faf9;
  --sky: #eaf3fb;
  --blue: #2563c9;
  --coral: #e5484d;
  --line: #e3eaf1;
  --shadow: 0 18px 40px -18px rgba(11, 37, 69, 0.22);
  color-scheme: light;
  color: var(--ink);
  background: #fff;
  min-height: 100vh;
  overflow-x: clip;
  font-family: 'Plus Jakarta Sans', system-ui, sans-serif;
}
a { text-decoration: none; color: inherit; }
svg { display: block; }
.wrap { max-width: 1200px; margin: 0 auto; padding: 0 24px; }

/* ---------- buttons ---------- */
.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 8px; padding: 10px 18px; border-radius: 10px;
  font-weight: 700; font-size: 14.5px; white-space: nowrap; transition: transform 0.15s, box-shadow 0.2s, background 0.2s, color 0.2s;
}
.btn svg { width: 18px; height: 18px; fill: currentColor; }
.btn.lg { padding: 15px 26px; font-size: 16px; border-radius: 12px; }
.btn.primary { background: var(--teal); color: #fff; box-shadow: 0 10px 22px -10px rgba(13, 138, 138, 0.8); }
.btn.primary:hover { background: var(--teal-dark); transform: translateY(-2px); }
.btn.outline { color: var(--navy); border: 1.5px solid #c9d6e3; background: #fff; }
.btn.outline:hover { border-color: var(--teal); color: var(--teal); }
.btn.white { background: #fff; color: var(--teal-dark); }
.btn.white:hover { transform: translateY(-2px); box-shadow: 0 12px 24px -12px rgba(0, 0, 0, 0.4); }
.btn.ghost-white { color: #fff; border: 1.5px solid rgba(255, 255, 255, 0.55); }
.btn.ghost-white:hover { background: rgba(255, 255, 255, 0.12); }

/* ---------- strip + header ---------- */
.strip { background: var(--navy); color: #c8d6e6; font-size: 13px; }
.strip-in { display: flex; justify-content: space-between; align-items: center; height: 38px; }
.strip span { display: inline-flex; align-items: center; gap: 8px; }
.strip svg { width: 15px; height: 15px; fill: #5fd3c9; }
.strip-em b { color: #fff; }
.strip-em svg { fill: #ff8a8e; }

.nav { position: sticky; top: 0; z-index: 30; background: rgba(255, 255, 255, 0.94); backdrop-filter: blur(12px); border-bottom: 1px solid transparent; transition: all 0.2s; }
.nav.scrolled { border-bottom-color: var(--line); box-shadow: 0 6px 24px -18px rgba(11, 37, 69, 0.35); }
.nav-in { position: relative; display: flex; align-items: center; gap: 28px; height: 76px; }
.brand { display: flex; align-items: center; gap: 11px; }
.logo {
  width: 42px; height: 42px; border-radius: 12px; display: grid; place-items: center; flex: none;
  background: linear-gradient(135deg, #12a5a0, #0b6f8f); box-shadow: 0 8px 18px -8px rgba(13, 138, 138, 0.8);
}
.logo svg { width: 20px; height: 20px; fill: #fff; }
.brand-text { font-weight: 800; font-size: 21px; color: var(--navy); letter-spacing: -0.02em; line-height: 1.05; }
.brand-text em { font-style: normal; color: var(--teal); }
.brand-text small { display: block; font-size: 11px; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); margin-top: 3px; }
.links { display: flex; gap: 4px; margin: 0 auto; }
.links a { color: var(--body); font-size: 15px; font-weight: 600; padding: 8px 14px; border-radius: 8px; transition: color 0.15s; }
.links a:hover { color: var(--teal); }
.actions { display: flex; align-items: center; gap: 10px; }
.burger { display: none; background: none; border: 0; padding: 6px; cursor: pointer; }
.burger svg { width: 24px; height: 24px; fill: var(--navy); }

/* ---------- hero ---------- */
.hero { position: relative; background: linear-gradient(160deg, #eef8f7 0%, #eaf3fb 55%, #f4f8fc 100%); overflow: hidden; }
.hero-bg { position: absolute; left: 0; right: 0; bottom: 0; width: 100%; height: 45%; }
.hero-in { position: relative; display: grid; grid-template-columns: 1.05fr 1fr; gap: 40px; align-items: center; padding-top: 72px; padding-bottom: 110px; }
.eyebrow {
  display: inline-flex; align-items: center; gap: 8px; font-size: 13.5px; font-weight: 700; color: var(--teal-dark);
  background: #fff; border: 1px solid #cfe9e6; padding: 7px 14px; border-radius: 999px; box-shadow: 0 6px 16px -12px rgba(13, 138, 138, 0.6);
}
.dot { width: 8px; height: 8px; border-radius: 50%; background: #22b07d; box-shadow: 0 0 0 4px rgba(34, 176, 125, 0.18); }
.hero h1 { font-size: clamp(38px, 5vw, 60px); line-height: 1.08; letter-spacing: -0.035em; color: var(--navy); margin: 22px 0 18px; font-weight: 800; }
.hl { color: var(--teal); position: relative; white-space: nowrap; z-index: 0; }
.hl::after { content: ''; position: absolute; left: 0; right: 0; bottom: 4px; height: 12px; background: rgba(13, 138, 138, 0.16); border-radius: 6px; z-index: -1; }
.lead { font-size: 18.5px; line-height: 1.65; color: var(--body); max-width: 560px; margin: 0 0 32px; }
.cta { display: flex; flex-wrap: wrap; gap: 12px; }
.checks { display: flex; flex-wrap: wrap; gap: 22px; list-style: none; padding: 0; margin: 30px 0 0; }
.checks li { display: inline-flex; align-items: center; gap: 8px; font-size: 14.5px; font-weight: 600; color: var(--ink); }
.checks svg { width: 20px; height: 20px; fill: #fff; background: #22b07d; border-radius: 50%; padding: 3px; }

.hero-art { position: relative; height: 500px; display: grid; place-items: center; }
.halo { position: absolute; width: 420px; height: 420px; border-radius: 50%; background: radial-gradient(circle, #d4efed 0%, #e3f0fa 55%, transparent 70%); }
.plus { position: absolute; color: var(--teal); font-weight: 800; opacity: 0.35; animation: float 6s ease-in-out infinite; }
.p1 { top: 40px; right: 70px; font-size: 40px; }
.p2 { bottom: 90px; left: 40px; font-size: 28px; animation-delay: 2s; color: var(--blue); }
.doc-frame {
  position: relative; width: 300px; height: 330px; border-radius: 160px 160px 32px 32px; padding: 26px 22px 0;
  background: linear-gradient(170deg, #ffffff, #e6f5f4); border: 1px solid #d6ecea; box-shadow: var(--shadow);
  display: flex; align-items: flex-end; justify-content: center; overflow: hidden;
}
.card {
  position: absolute; display: flex; align-items: center; gap: 12px; padding: 12px 16px; border-radius: 14px; background: #fff;
  border: 1px solid var(--line); box-shadow: var(--shadow); font-size: 13px; color: var(--muted); animation: float 6s ease-in-out infinite;
}
.card b { display: block; color: var(--navy); font-size: 14px; }
.c1 { top: 56px; left: 0; }
.c2 { top: 190px; right: -6px; animation-delay: 1.5s; }
.c3 { bottom: 90px; left: -10px; animation-delay: 3s; }
.c4 { bottom: 26px; right: 16px; max-width: 230px; animation-delay: 2.2s; color: var(--ink); line-height: 1.45; font-size: 13.5px; border-bottom-right-radius: 4px; }
@keyframes float { 50% { transform: translateY(-10px); } }
.ci { width: 38px; height: 38px; border-radius: 11px; display: grid; place-items: center; flex: none; }
.ci svg { width: 19px; height: 19px; }
.ci.teal { background: var(--teal-soft); } .ci.teal svg { fill: var(--teal); }
.ci.rose { background: #ffecec; animation: beat 1.3s ease-in-out infinite; } .ci.rose svg { fill: var(--coral); }
.ci.blue { background: var(--sky); } .ci.blue svg { fill: var(--blue); }
@keyframes beat { 0%, 100% { transform: scale(1); } 20% { transform: scale(1.12); } 40% { transform: scale(1); } 60% { transform: scale(1.08); } }
.ecg b small { font-size: 12px; color: var(--muted); font-weight: 600; }
.ecg svg { width: 110px; height: 24px; }
.ecg path { fill: none; stroke: var(--coral); stroke-width: 2; stroke-linejoin: round; stroke-dasharray: 160; animation: trace 2.4s linear infinite; }
@keyframes trace { from { stroke-dashoffset: 160; } to { stroke-dashoffset: 0; } }

/* ---------- highlights band ---------- */
.band-wrap { position: relative; z-index: 2; margin-top: -56px; }
.band {
  display: grid; grid-template-columns: repeat(4, 1fr); background: #fff; border-radius: 18px;
  box-shadow: 0 24px 50px -24px rgba(11, 37, 69, 0.3); border: 1px solid var(--line); overflow: hidden;
}
.band-item { padding: 26px 28px; display: flex; flex-direction: column; gap: 4px; }
.band-item + .band-item { border-left: 1px solid var(--line); }
.band-item b { font-size: 26px; color: var(--teal); letter-spacing: -0.02em; }
.band-item span { color: var(--muted); font-size: 14px; font-weight: 600; }

/* ---------- sections ---------- */
.section { padding: 96px 0; }
.section.soft { background: var(--mint); }
.head { text-align: center; max-width: 680px; margin: 0 auto 52px; }
.kicker { display: inline-block; font-size: 13px; font-weight: 800; letter-spacing: 0.14em; text-transform: uppercase; color: var(--teal); }
.kicker.coral { color: var(--coral); }
.head h2, .em-copy h2, .join h2 { font-size: clamp(28px, 3.4vw, 40px); letter-spacing: -0.03em; line-height: 1.15; color: var(--navy); margin: 10px 0 0; font-weight: 800; }
.head p { color: var(--body); font-size: 17px; line-height: 1.6; margin: 14px 0 0; }

.steps { display: grid; grid-template-columns: repeat(4, 1fr); gap: 24px; position: relative; }
.steps::before { content: ''; position: absolute; top: 36px; left: 12%; right: 12%; border-top: 2px dashed #c4e2df; }
.step { position: relative; text-align: center; padding: 0 8px; }
.step-ic {
  position: relative; width: 72px; height: 72px; margin: 0 auto; border-radius: 50%; display: grid; place-items: center;
  background: #fff; border: 2px solid #cfe9e6; box-shadow: 0 10px 24px -14px rgba(13, 138, 138, 0.7); transition: all 0.2s;
}
.step-ic svg { width: 28px; height: 28px; fill: var(--teal); }
.step-ic i {
  position: absolute; top: -4px; right: -4px; width: 26px; height: 26px; border-radius: 50%; background: var(--navy); color: #fff;
  font-style: normal; font-size: 12.5px; font-weight: 800; display: grid; place-items: center; border: 2px solid #fff;
}
.step:hover .step-ic { background: var(--teal); border-color: var(--teal); }
.step:hover .step-ic svg { fill: #fff; }
.step h3, .feature h3, .role h3 { font-size: 18px; color: var(--navy); margin: 18px 0 8px; letter-spacing: -0.01em; }
.step p, .feature p { color: var(--body); line-height: 1.6; margin: 0; font-size: 15px; }

.features { display: grid; grid-template-columns: repeat(3, 1fr); gap: 22px; }
.feature {
  padding: 30px; border-radius: 18px; background: #fff; border: 1px solid var(--line); transition: all 0.25s; position: relative; overflow: hidden;
}
.feature::after { content: ''; position: absolute; left: 0; bottom: 0; height: 3px; width: 0; background: var(--teal); transition: width 0.3s; }
.feature:hover { transform: translateY(-4px); box-shadow: var(--shadow); }
.feature:hover::after { width: 100%; }
.f-ic { width: 56px; height: 56px; border-radius: 16px; display: grid; place-items: center; background: var(--teal-soft); transition: background 0.25s; }
.f-ic svg { width: 26px; height: 26px; fill: var(--teal); transition: fill 0.25s; }
.feature:hover .f-ic { background: var(--teal); }
.feature:hover .f-ic svg { fill: #fff; }

/* ---------- emergency ---------- */
.emergency {
  display: grid; grid-template-columns: 240px 1fr; gap: 52px; align-items: center; padding: 48px 52px; border-radius: 24px;
  background: linear-gradient(135deg, #fff5f5, #ffffff 60%); border: 1px solid #f6d3d4; box-shadow: 0 24px 50px -30px rgba(229, 72, 77, 0.45);
}
.em-art svg { width: 100%; height: auto; overflow: visible; }
.em-ring { fill: none; stroke: #f3b4b6; stroke-width: 2; transform-origin: center; transform-box: fill-box; animation: siren 2.4s ease-out infinite; }
.em-ring.r2 { animation-delay: 1.2s; }
@keyframes siren { from { transform: scale(0.78); opacity: 1; } to { transform: scale(1.05); opacity: 0; } }
.em-warn { font-size: 16.5px; line-height: 1.65; color: var(--ink); margin: 18px 0; padding: 16px 20px; border-radius: 12px; background: #fff; border-left: 4px solid var(--coral); box-shadow: 0 6px 18px -14px rgba(229, 72, 77, 0.6); }
.em-numbers { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 20px; }
.em-numbers span { display: inline-flex; align-items: baseline; gap: 8px; padding: 8px 14px; border-radius: 10px; background: #ffecec; color: #a3292d; font-size: 13.5px; font-weight: 600; }
.em-numbers b { font-size: 20px; color: var(--coral); }
.em-list { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 12px; }
.em-list li { display: flex; gap: 12px; align-items: center; color: var(--body); font-size: 15.5px; }
.em-list svg, .role li svg { width: 22px; height: 22px; flex: none; fill: #fff; background: var(--teal); border-radius: 50%; padding: 4px; }

/* ---------- roles ---------- */
.roles { display: grid; grid-template-columns: repeat(3, 1fr); gap: 22px; }
.role { --c: var(--teal); --cs: var(--teal-soft); padding: 32px; border-radius: 18px; background: #fff; border: 1px solid var(--line); border-top: 4px solid var(--c); transition: all 0.25s; }
.role:hover { transform: translateY(-4px); box-shadow: var(--shadow); }
.role.blue { --c: var(--blue); --cs: var(--sky); }
.role.navy { --c: var(--navy); --cs: #e8edf4; }
.r-ic { width: 56px; height: 56px; border-radius: 16px; display: grid; place-items: center; background: var(--cs); }
.r-ic svg { width: 27px; height: 27px; fill: var(--c); }
.role ul { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 12px; }
.role li { display: flex; gap: 10px; align-items: center; color: var(--body); font-size: 15px; }
.role li svg { background: var(--c); }

/* ---------- join ---------- */
.join {
  display: grid; grid-template-columns: 130px 1fr auto; gap: 32px; align-items: center; padding: 44px 52px; border-radius: 24px;
  background: linear-gradient(120deg, #0d8a8a 0%, #0b6f8f 55%, #0b2545 100%); box-shadow: 0 30px 60px -30px rgba(11, 37, 69, 0.7);
  position: relative; overflow: hidden;
}
.join::before { content: ''; position: absolute; width: 340px; height: 340px; border-radius: 50%; right: -100px; top: -160px; background: rgba(255, 255, 255, 0.07); }
.join-avatar { width: 130px; height: 140px; background: #fff; border-radius: 70px 70px 20px 20px; padding: 10px 8px 0; display: flex; align-items: flex-end; overflow: hidden; }
.join h2 { color: #fff; }
.join p { margin: 10px 0 0; color: rgba(255, 255, 255, 0.85); font-size: 16.5px; line-height: 1.55; }
.join-cta { display: flex; flex-direction: column; gap: 10px; position: relative; }

/* ---------- footer ---------- */
.footer { background: var(--navy); color: #a9bbd0; padding-top: 64px; }
.foot-grid { display: grid; grid-template-columns: 1.6fr 1fr 1fr 1fr; gap: 32px; padding-bottom: 44px; }
.brand.light .brand-text { color: #fff; }
.brand.light .brand-text em { color: #5fd3c9; }
.about { margin: 16px 0 0; line-height: 1.65; font-size: 14.5px; max-width: 340px; }
.footer h4 { color: #fff; font-size: 15px; margin: 6px 0 14px; }
.footer a { display: block; padding: 5px 0; font-size: 14.5px; color: #a9bbd0; transition: color 0.15s; }
.footer a:hover { color: #5fd3c9; }
.em-foot { margin: 0; line-height: 1.9; font-size: 14.5px; }
.foot-bottom { display: flex; justify-content: space-between; gap: 20px; padding-top: 22px; padding-bottom: 28px; border-top: 1px solid rgba(255, 255, 255, 0.1); font-size: 13px; }

/* ---------- responsive ---------- */
@media (max-width: 1080px) {
  .links {
    display: none; position: absolute; top: 76px; left: 0; right: 0; flex-direction: column; padding: 12px 24px 18px;
    background: #fff; border-bottom: 1px solid var(--line); box-shadow: 0 18px 30px -20px rgba(11, 37, 69, 0.4);
  }
  .links.open { display: flex; }
  .burger { display: block; }
  .actions { margin-left: auto; }
  .hero-in { grid-template-columns: 1fr; padding-bottom: 120px; }
  .hero-art { height: 460px; }
  .band { grid-template-columns: repeat(2, 1fr); }
  .band-item:nth-child(3) { border-left: 0; }
  .band-item:nth-child(n + 3) { border-top: 1px solid var(--line); }
  .steps { grid-template-columns: repeat(2, 1fr); row-gap: 40px; }
  .steps::before { display: none; }
  .features, .roles { grid-template-columns: 1fr 1fr; }
  .emergency { grid-template-columns: 1fr; padding: 34px; }
  .em-art { max-width: 170px; }
  .join { grid-template-columns: 1fr; text-align: center; justify-items: center; }
  .foot-grid { grid-template-columns: 1fr 1fr; }
}
@media (max-width: 640px) {
  .wrap { padding: 0 18px; }
  .strip-in > span:first-child { display: none; }
  .strip-in { justify-content: center; }
  .nav-in { height: 66px; gap: 10px; }
  .brand-text small { display: none; }
  .links { top: 66px; }
  .actions .btn.outline { display: none; }
  .actions .btn { padding: 9px 12px; font-size: 13.5px; }
  .hero-in { padding-top: 44px; }
  .hero-art { transform: scale(0.78); height: 400px; margin: -30px 0; }
  .c1, .c3 { left: -36px; }
  .c2, .c4 { right: -36px; }
  .band-wrap { margin-top: -40px; }
  .band-item { padding: 18px; }
  .band-item b { font-size: 21px; }
  .steps, .features, .roles { grid-template-columns: 1fr; }
  .section { padding: 72px 0; }
  .emergency, .join { padding: 28px 22px; }
  .foot-grid { grid-template-columns: 1fr; }
  .foot-bottom { flex-direction: column; }
}
</style>
