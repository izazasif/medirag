<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import { homeFor } from '../dashboard/util'
import DoctorAvatar from '../components/DoctorAvatar.vue'

const router = useRouter()
const route = useRoute()
const mode = ref(['register', 'forgot'].includes(route.query.mode) ? route.query.mode : 'login') // 'login' | 'register' | 'forgot'
const busy = ref(false)
const error = ref('')
const preview = ref(null)
const specialties = ref(['General medicine'])
const adminAllowed = ref(false) // only while no admin account exists
onMounted(async () => {
  adminAllowed.value = (await api.canRegisterAdmin().catch(() => ({}))).allowed
  specialties.value = (await api.specialties().catch(() => ({ specialties: specialties.value }))).specialties
})

const form = reactive({
  first_name: '',
  last_name: '',
  email: '',
  phone: '',
  password: '',
  type: 'patient',
  specialty: 'General medicine',
  image: null,
})

const isRegister = computed(() => mode.value === 'register')

// Forgot password: step 1 asks for the email, step 2 takes the code from the server console.
const reset = reactive({ step: 'email', email: '', code: '', password: '', confirm: '', message: '' })

function startForgot() {
  reset.email = form.email
  reset.step = 'email'
  reset.code = reset.password = reset.confirm = reset.message = ''
  switchMode('forgot')
}

async function requestCode() {
  error.value = ''
  busy.value = true
  try {
    reset.message = (await api.forgotPassword(reset.email)).message
    reset.step = 'code'
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

async function submitReset() {
  error.value = ''
  if (reset.password !== reset.confirm) {
    error.value = "The two passwords don't match"
    return
  }
  busy.value = true
  try {
    const user = await api.resetPassword(reset.email, reset.code, reset.password)
    router.replace(homeFor(user))
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

function switchMode(m) {
  mode.value = m
  error.value = ''
}

function pickImage(e) {
  const file = e.target.files?.[0] || null
  if (file && file.size > 2 * 1024 * 1024) {
    error.value = 'Image must be 2 MB or smaller'
    e.target.value = ''
    return
  }
  form.image = file
  if (preview.value) URL.revokeObjectURL(preview.value)
  preview.value = file ? URL.createObjectURL(file) : null
}

async function submit() {
  error.value = ''
  busy.value = true
  try {
    const fields = { ...form, specialty: form.type === 'doctor' ? form.specialty : '' }
    const user = isRegister.value ? await api.register(fields) : await api.login(form.email, form.password)
    // The router guard sends a next page the role may not open back to the role's home.
    router.replace(route.query.next || homeFor(user))
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="auth">
    <!-- brand panel -->
    <aside class="side">
      <RouterLink to="/" class="brand">
        <span class="logo"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z" /></svg></span>
        <span>Dr.<em>Liam</em></span>
      </RouterLink>
      <div class="side-body">
        <div class="side-avatar" aria-hidden="true"><DoctorAvatar mood="idle" /></div>
        <h2>{{ isRegister ? 'Join a smarter way to manage your health' : 'Good to see you again' }}</h2>
        <ul>
          <li><span>✓</span> Trusted answers from Dr. Liam, day and night</li>
          <li><span>✓</span> Book doctor appointments in under a minute</li>
          <li><span>✓</span> Your history and test reports in one secure place</li>
        </ul>
      </div>
      <p class="side-em">Emergency? Don't wait online. Call <b>1122</b> · <b>911</b> · <b>112</b></p>
    </aside>

    <!-- form -->
    <main class="main">
      <RouterLink to="/" class="back">← Back to home</RouterLink>
      <form v-if="mode === 'forgot'" class="card" @submit.prevent="reset.step === 'email' ? requestCode() : submitReset()">
        <h1>Reset your password</h1>
        <template v-if="reset.step === 'email'">
          <p class="sub">Enter your account email. Admins get a one-time code; doctors and patients are reset by their administrator.</p>
          <label><span>Email <b>*</b></span><input v-model="reset.email" type="email" required autocomplete="email" placeholder="you@example.com" /></label>
        </template>
        <template v-else>
          <div class="notice">
            <strong>Check the server console</strong>
            <p>{{ reset.message }}</p>
          </div>
          <label><span>Reset code <b>*</b></span>
            <input v-model="reset.code" required inputmode="numeric" autocomplete="one-time-code" maxlength="8" placeholder="8-digit code" class="code" />
          </label>
          <div class="grid2">
            <label><span>New password <b>*</b></span><input v-model="reset.password" type="password" required minlength="6" autocomplete="new-password" placeholder="At least 6 characters" /></label>
            <label><span>Confirm <b>*</b></span><input v-model="reset.confirm" type="password" required minlength="6" autocomplete="new-password" placeholder="Type it again" /></label>
          </div>
        </template>

        <p v-if="error" class="error">{{ error }}</p>
        <button class="submit" :disabled="busy">
          {{ busy ? 'Please wait…' : reset.step === 'email' ? 'Send reset code' : 'Set new password and log in' }}
        </button>
        <p class="switch">
          <a v-if="reset.step === 'code'" href="#" @click.prevent="reset.step = 'email'">Send a new code</a>
          <template v-if="reset.step === 'code'"> · </template>
          <a href="#" @click.prevent="switchMode('login')">Back to log in</a>
        </p>
      </form>

      <form v-else class="card" @submit.prevent="submit">
        <h1>{{ isRegister ? 'Create your account' : 'Log in to Dr. Liam' }}</h1>
        <p class="sub">
          {{ isRegister ? 'Free for patients and doctors. Fields marked * are required.' : 'You will go straight to your own space: chat for patients, dashboard for doctors and admins.' }}
        </p>

        <div class="tabs">
          <button type="button" :class="{ on: !isRegister }" @click="switchMode('login')">Log in</button>
          <button type="button" :class="{ on: isRegister }" @click="switchMode('register')">Join us</button>
        </div>

        <template v-if="isRegister">
          <label class="avatar-pick">
            <span class="avatar-circle">
              <img v-if="preview" :src="preview" alt="" />
              <svg v-else viewBox="0 0 24 24" aria-hidden="true"><path d="M12 12a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9zm0 2c-4.4 0-8 2.2-8 5v2h16v-2c0-2.8-3.6-5-8-5z" /></svg>
            </span>
            <span class="pick-text">
              <strong>{{ form.image ? form.image.name : 'Add a profile photo' }}</strong>
              <small>Optional · PNG, JPG or WebP up to 2 MB</small>
            </span>
            <input type="file" accept="image/png,image/jpeg,image/gif,image/webp" hidden @change="pickImage" />
          </label>

          <div class="grid2">
            <label><span>First name <b>*</b></span><input v-model="form.first_name" required autocomplete="given-name" placeholder="Ayesha" /></label>
            <label>Last name<input v-model="form.last_name" autocomplete="family-name" placeholder="Malik" /></label>
          </div>
        </template>

        <label><span>Email <b v-if="isRegister">*</b></span><input v-model="form.email" type="email" required autocomplete="email" placeholder="you@example.com" /></label>

        <template v-if="isRegister">
          <div class="grid2">
            <label><span>Phone <b>*</b></span><input v-model="form.phone" type="tel" required autocomplete="tel" placeholder="+92 300 1234567" /></label>
            <label><span>I am a <b>*</b></span>
              <select v-model="form.type" required>
                <option value="patient">Patient</option>
                <option value="doctor">Doctor</option>
                <option v-if="adminAllowed" value="admin">Admin (first admin only)</option>
              </select>
            </label>
          </div>
          <label v-if="form.type === 'doctor'"><span>Specialty <b>*</b></span>
            <select v-model="form.specialty" required>
              <option v-for="s in specialties" :key="s" :value="s">{{ s }}</option>
            </select>
          </label>
        </template>

        <label><span class="pw-row">Password <b v-if="isRegister">*</b><a v-if="!isRegister" href="#" class="forgot" @click.prevent="startForgot">Forgot password?</a></span>
          <input
            v-model="form.password"
            type="password"
            required
            :minlength="isRegister ? 6 : undefined"
            :autocomplete="isRegister ? 'new-password' : 'current-password'"
            :placeholder="isRegister ? 'At least 6 characters' : 'Your password'"
          />
        </label>

        <p v-if="error" class="error">{{ error }}</p>

        <button class="submit" :disabled="busy">
          {{ busy ? 'Please wait…' : isRegister ? 'Create my account' : 'Log in' }}
        </button>
        <p class="switch">
          <template v-if="isRegister">Already have an account? <a href="#" @click.prevent="switchMode('login')">Log in</a></template>
          <template v-else>New to Dr. Liam? <a href="#" @click.prevent="switchMode('register')">Join us, it's free</a></template>
        </p>
      </form>
    </main>
  </div>
</template>

<style scoped>
.auth {
  --navy: #0b2545; --ink: #1f3550; --body: #4a5d73; --muted: #6b7f95; --teal: #0d8a8a; --teal-dark: #0a6f70;
  --line: #dbe4ee; --coral: #e5484d;
  color-scheme: light; display: grid; grid-template-columns: minmax(360px, 0.9fr) 1.1fr; min-height: 100vh;
  background: #f4f8fb; color: var(--ink); font-family: 'Plus Jakarta Sans', system-ui, sans-serif;
}
a { text-decoration: none; }

/* brand panel */
.side {
  position: relative; display: flex; flex-direction: column; padding: 32px 44px; color: #fff; overflow: hidden;
  background: linear-gradient(155deg, #0d8a8a 0%, #0b6f8f 50%, #0b2545 100%);
}
.side::before, .side::after { content: ''; position: absolute; border-radius: 50%; background: rgba(255, 255, 255, 0.06); }
.side::before { width: 420px; height: 420px; right: -160px; top: -120px; }
.side::after { width: 300px; height: 300px; left: -120px; bottom: -100px; }
.brand { position: relative; display: flex; align-items: center; gap: 11px; color: #fff; font-weight: 800; font-size: 21px; letter-spacing: -0.02em; }
.brand em { font-style: normal; color: #7ee3da; }
.logo { width: 42px; height: 42px; border-radius: 12px; display: grid; place-items: center; background: rgba(255, 255, 255, 0.16); border: 1px solid rgba(255, 255, 255, 0.3); }
.logo svg { width: 20px; fill: #fff; }
.side-body { position: relative; margin: auto 0; padding: 40px 0; }
.side-avatar {
  width: 150px; height: 160px; background: #fff; border-radius: 80px 80px 24px 24px; padding: 12px 10px 0;
  display: flex; align-items: flex-end; overflow: hidden; box-shadow: 0 24px 50px -20px rgba(0, 0, 0, 0.45); margin-bottom: 28px;
}
.side h2 { font-size: 30px; line-height: 1.2; letter-spacing: -0.02em; margin: 0 0 22px; max-width: 420px; }
.side ul { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 14px; }
.side li { display: flex; align-items: center; gap: 12px; font-size: 15.5px; color: rgba(255, 255, 255, 0.9); }
.side li span { width: 26px; height: 26px; border-radius: 50%; flex: none; display: grid; place-items: center; background: rgba(255, 255, 255, 0.18); font-size: 13px; font-weight: 800; }
.side-em { position: relative; margin: 0; padding: 12px 16px; border-radius: 12px; background: rgba(0, 0, 0, 0.18); font-size: 13.5px; color: rgba(255, 255, 255, 0.9); }
.side-em b { color: #fff; }

/* form */
.main { display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 40px 24px; position: relative; }
.back { position: absolute; top: 28px; right: 32px; color: var(--muted); font-size: 14px; font-weight: 600; }
.back:hover { color: var(--teal); }
.card {
  width: 100%; max-width: 480px; display: flex; flex-direction: column; gap: 16px; background: #fff; border: 1px solid var(--line);
  border-radius: 20px; padding: 36px; box-shadow: 0 30px 60px -36px rgba(11, 37, 69, 0.35); animation: rise 0.45s ease both;
}
@keyframes rise { from { opacity: 0; transform: translateY(12px); } }
.card h1 { margin: 0; font-size: 26px; color: var(--navy); letter-spacing: -0.02em; }
.sub { margin: -8px 0 4px; color: var(--body); font-size: 14.5px; line-height: 1.55; }
.tabs { display: grid; grid-template-columns: 1fr 1fr; background: #eef3f8; border-radius: 12px; padding: 4px; }
.tabs button { background: transparent; color: var(--body); padding: 10px; font-family: inherit; font-weight: 700; font-size: 14px; border: 0; border-radius: 9px; cursor: pointer; }
.tabs button.on { background: #fff; color: var(--teal-dark); box-shadow: 0 4px 12px -6px rgba(11, 37, 69, 0.35); }

label { display: flex; flex-direction: column; gap: 6px; font-size: 13.5px; font-weight: 600; color: var(--ink); }
label b { color: var(--coral); }
input, select {
  font-family: inherit; font-size: 15px; color: var(--navy); background: #fff; border: 1.5px solid var(--line); border-radius: 10px;
  padding: 11px 13px; outline: 0; transition: border-color 0.2s, box-shadow 0.2s;
}
input::placeholder { color: #9aabbe; }
input:focus, select:focus { border-color: var(--teal); box-shadow: 0 0 0 4px rgba(13, 138, 138, 0.12); }
.grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }

.avatar-pick { flex-direction: row; align-items: center; gap: 14px; cursor: pointer; padding: 12px; border: 1.5px dashed var(--line); border-radius: 14px; transition: border-color 0.2s; }
.avatar-pick:hover { border-color: var(--teal); }
.avatar-circle { width: 56px; height: 56px; flex: none; border-radius: 50%; overflow: hidden; display: grid; place-items: center; background: #e3f4f3; }
.avatar-circle img { width: 100%; height: 100%; object-fit: cover; }
.avatar-circle svg { width: 28px; fill: var(--teal); }
.pick-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.pick-text strong { font-size: 14px; color: var(--navy); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pick-text small { color: var(--muted); font-weight: 500; font-size: 12.5px; }

.submit {
  margin-top: 4px; padding: 14px; border: 0; border-radius: 12px; cursor: pointer; font-family: inherit; font-weight: 700; font-size: 15.5px;
  background: var(--teal); color: #fff; box-shadow: 0 12px 24px -12px rgba(13, 138, 138, 0.9); transition: background 0.2s, transform 0.15s;
}
.submit:hover:not(:disabled) { background: var(--teal-dark); transform: translateY(-1px); }
.submit:disabled { background: #9fb7c4; cursor: not-allowed; box-shadow: none; }
.error { margin: 0; padding: 10px 12px; border-radius: 10px; background: #fff0f0; color: #b4262b; font-size: 14px; border: 1px solid #f6cfd0; }
.switch { margin: 0; text-align: center; color: var(--body); font-size: 14px; }
.switch a { color: var(--teal); font-weight: 700; }
.pw-row { display: flex; align-items: baseline; gap: 4px; }
.forgot { margin-left: auto; color: var(--teal); font-weight: 600; font-size: 13px; }
.forgot:hover { color: var(--teal-dark); text-decoration: underline; }
.notice { padding: 12px 14px; border-radius: 12px; background: #e3f4f3; border: 1px solid #bfe6e2; color: var(--ink); }
.notice strong { color: var(--teal-dark); font-size: 14px; }
.notice p { margin: 4px 0 0; font-size: 13.5px; line-height: 1.5; color: var(--body); }
.code { font-family: 'JetBrains Mono', ui-monospace, monospace; letter-spacing: 0.3em; font-size: 18px; }

@media (max-width: 900px) {
  .auth { grid-template-columns: 1fr; grid-template-rows: auto 1fr; }
  .side { padding: 22px 24px; }
  .side-body, .side-em { display: none; }
  .back { position: static; align-self: flex-start; margin-bottom: 14px; }
  .main { justify-content: flex-start; padding: 24px 16px 40px; }
}
@media (max-width: 480px) {
  .card { padding: 24px 20px; }
  .grid2 { grid-template-columns: 1fr; }
}
</style>
