<template>
  <div class="min-h-screen bg-slate-50 pb-12">
    <header class="bg-white border-b border-slate-200 sticky top-0 z-40">
      <div class="max-w-7xl mx-auto px-4 md:px-6 py-3.5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 class="text-base md:text-lg font-bold text-slate-900">HITAM Live Project Tracker</h1>
          <p class="text-xs text-slate-500">All projects</p>
        </div>
        <div class="flex items-center gap-2">
          <span class="hidden sm:inline text-xs font-semibold text-slate-700 mr-1">{{ authStore.user?.name }}</span>
          <button v-if="isAdmin" @click="openForm(null)" class="px-3 py-1.5 rounded-md bg-[#3f8f31] hover:bg-[#347829] text-white text-xs font-bold">Add project</button>
          <button @click="handleLogout" class="px-3 py-1.5 rounded-md bg-white hover:bg-slate-100 border border-slate-200 text-xs font-medium text-slate-700">Sign out</button>
        </div>
      </div>
    </header>

    <main class="max-w-7xl mx-auto px-4 md:px-6 py-6 space-y-8">
      <!-- Date range -->
      <div class="flex flex-wrap items-end gap-3">
        <div class="flex flex-wrap gap-1.5">
          <button v-for="p in PRESETS" :key="p.days" @click="setPreset(p.days)" :aria-pressed="activeDays === p.days" :class="['px-3 py-1.5 rounded-md text-xs font-semibold border', activeDays === p.days ? 'bg-slate-800 text-white border-slate-800' : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-100']">{{ p.label }}</button>
        </div>
        <label class="text-xs font-semibold text-slate-600">From
          <input type="date" v-model="start" :max="end" @change="activeDays = null" class="ml-1 rounded-md border border-slate-300 bg-white py-1.5 px-2 text-xs font-normal">
        </label>
        <label class="text-xs font-semibold text-slate-600">To
          <input type="date" v-model="end" :min="start" @change="activeDays = null" class="ml-1 rounded-md border border-slate-300 bg-white py-1.5 px-2 text-xs font-normal">
        </label>
        <label class="text-xs font-medium text-slate-600 flex items-center gap-1.5 py-1.5">
          <input type="checkbox" v-model="includeArchived"> Show archived projects
        </label>
      </div>

      <p v-if="error" role="alert" class="p-3 bg-red-50 text-red-700 text-sm rounded-md border border-red-200">
        {{ error }} <button @click="load" class="underline font-bold">Try again</button>
      </p>
      <p v-if="!data && !error" class="text-sm text-slate-500">Loading projects...</p>

      <template v-if="data">
        <!-- Totals -->
        <dl class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 bg-white border border-slate-200 rounded-lg divide-x divide-y lg:divide-y-0 divide-slate-100 overflow-hidden">
          <div v-for="t in totals" :key="t.label" class="p-4">
            <dt class="text-xs text-slate-500">{{ t.label }}</dt>
            <dd class="text-2xl font-bold text-slate-900 mt-1">{{ t.value }}</dd>
            <dd class="text-xs text-slate-500 mt-0.5">{{ t.note }}</dd>
          </div>
        </dl>

        <PendingRequests @decided="load" />

        <!-- Projects -->
        <section>
          <h2 class="text-lg font-bold text-slate-900 mb-3">Projects</h2>
          <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            <article v-for="p in data.projects" :key="p.id" class="bg-white border border-slate-200 rounded-lg overflow-hidden flex flex-col">
              <div class="px-4 py-3 text-white flex items-center justify-between gap-2" :style="{ background: p.color }">
                <h3 class="font-bold truncate">{{ p.name }}</h3>
                <span v-if="p.status === 'archived'" class="text-xs font-semibold shrink-0">Archived</span>
                <button v-if="isAdmin" @click="openForm(p)" class="text-xs font-semibold underline shrink-0" :aria-label="`Edit ${p.name}`">Edit</button>
              </div>
              <div class="p-4 flex-1 flex flex-col gap-4">
                <p v-if="p.description" class="text-xs text-slate-600">{{ p.description }}</p>
                <dl class="grid grid-cols-3 gap-y-3 gap-x-2 text-sm">
                  <div v-for="s in projectStats(p)" :key="s.label">
                    <dt class="text-xs text-slate-500">{{ s.label }}</dt>
                    <dd class="font-bold text-slate-900">{{ s.value }}</dd>
                  </div>
                </dl>
                <HoursChart class="mt-auto" :bars="chart.series[p.id]" :max="chart.max" :unit="chart.unit" />
                <button @click="openProject(p.name)" class="w-full py-2 rounded-md bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-bold">Open {{ p.name }}</button>
              </div>
            </article>
          </div>
          <details v-if="data.trend.length" class="mt-3 text-xs text-slate-600">
            <summary class="cursor-pointer font-semibold">Hours per {{ chart.unit }} as a table</summary>
            <div class="overflow-x-auto mt-2 bg-white border border-slate-200 rounded-lg max-h-72">
              <table class="w-full text-left">
                <thead><tr class="border-b border-slate-200"><th class="p-2">{{ chart.unit === 'day' ? 'Day' : 'Week from' }}</th><th v-for="p in data.projects" :key="p.id" class="p-2 text-right">{{ p.name }}</th></tr></thead>
                <tbody><tr v-for="(label, i) in chart.labels" :key="label" class="border-b border-slate-100"><td class="p-2">{{ label }}</td><td v-for="p in data.projects" :key="p.id" class="p-2 text-right tabular-nums">{{ chart.series[p.id][i].hours }}</td></tr></tbody>
              </table>
            </div>
          </details>
        </section>

        <!-- Students -->
        <section>
          <div class="flex flex-wrap items-end justify-between gap-3 mb-3">
            <div>
              <h2 class="text-lg font-bold text-slate-900">Students</h2>
              <p class="text-xs text-slate-500">A student in two projects has a row for each. Attendance is days with logged hours, out of days anyone in the project logged.</p>
            </div>
            <button @click="exportCSV" :disabled="!rows.length" class="px-3 py-1.5 rounded-md bg-white hover:bg-slate-100 border border-slate-300 text-xs font-bold text-slate-700 disabled:opacity-50">Export CSV</button>
          </div>

          <div class="flex flex-wrap gap-2 mb-3">
            <input v-model="search" type="search" aria-label="Search students" placeholder="Search name or roll number" class="w-full sm:w-64 rounded-md border border-slate-300 bg-white py-1.5 px-3 text-sm">
            <select v-model="projectFilter" aria-label="Filter by project" class="rounded-md border border-slate-300 bg-white py-1.5 px-2 text-sm">
              <option value="">All projects</option>
              <option v-for="p in data.projects" :key="p.id" :value="p.name">{{ p.name }}</option>
            </select>
            <select v-model="teamFilter" aria-label="Filter by team" class="rounded-md border border-slate-300 bg-white py-1.5 px-2 text-sm">
              <option value="">All teams</option>
              <option v-for="t in teamOptions" :key="t" :value="t">{{ t }}</option>
            </select>
            <select v-model="attention" aria-label="Filter by progress" class="rounded-md border border-slate-300 bg-white py-1.5 px-2 text-sm">
              <option value="">Everyone</option>
              <option value="shortage">Below 75% attendance ({{ counts.shortage }})</option>
              <option value="quiet">No log in the last 7 days ({{ counts.quiet }})</option>
              <option value="today">Not logged today ({{ counts.today }})</option>
            </select>
          </div>

          <div class="relative bg-white border border-slate-200 rounded-lg overflow-x-auto">
            <table class="w-full text-left text-sm min-w-[820px]">
              <thead>
                <tr class="border-b border-slate-200 text-xs text-slate-600">
                  <th v-for="c in COLUMNS" :key="c.key" :class="['p-3 font-semibold', c.numeric && 'text-right']" :aria-sort="sortKey === c.key ? (sortDown ? 'descending' : 'ascending') : 'none'">
                    <button @click="sortBy(c)" class="font-semibold hover:text-slate-900">{{ c.label }}<span aria-hidden="true">{{ sortKey === c.key ? (sortDown ? ' ↓' : ' ↑') : '' }}</span></button>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-if="!rows.length"><td :colspan="COLUMNS.length" class="p-8 text-center text-slate-500">No students match these filters.</td></tr>
                <tr v-for="s in rows" :key="`${s.projectId}-${s.rollNumber}`" class="border-b border-slate-100 last:border-0 hover:bg-slate-50">
                  <td class="p-3"><button @click="openProject(s.company, s.rollNumber)" class="font-semibold text-slate-900 hover:underline text-left">{{ s.name }}</button></td>
                  <td class="p-3 font-mono text-xs text-slate-600">{{ s.rollNumber }}</td>
                  <td class="p-3"><span class="inline-flex items-center gap-1.5"><span class="w-2.5 h-2.5 rounded-sm shrink-0" :style="{ background: colors[s.projectId] }"></span>{{ s.company }}</span></td>
                  <td class="p-3 text-slate-600">{{ s.team || 'Unassigned' }}</td>
                  <td class="p-3 text-right tabular-nums">{{ s.presentDays }} of {{ s.workingDays }}</td>
                  <td class="p-3 text-right tabular-nums">{{ s.totalHours }}</td>
                  <td :class="['p-3 text-right tabular-nums font-bold', s.attendance < 75 ? 'text-red-700' : 'text-slate-900']">{{ s.attendance }}%<span v-if="s.attendance < 75" class="sr-only"> (below 75%)</span></td>
                  <td class="p-3 text-right text-slate-600 whitespace-nowrap">{{ s.loggedToday ? 'Today' : s.lastLogDate || 'Never' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p class="text-xs text-slate-500 mt-2">{{ rows.length }} of {{ data.students.length }} rows</p>
        </section>
      </template>
    </main>

    <ProjectFormModal v-if="formOpen" :project="editing" @close="formOpen = false" @saved="onSaved" />
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { apiFetch, errorText } from '../api'
import HoursChart from '../components/HoursChart.vue'
import PendingRequests from '../components/PendingRequests.vue'
import ProjectFormModal from '../components/ProjectFormModal.vue'

const router = useRouter()
const authStore = useAuthStore()
const isAdmin = computed(() => authStore.user?.role === 'admin')

// Same day format as the rest of the app
const dayOffset = (offset, from) => {
  const d = from ? new Date(from) : new Date()
  d.setUTCDate(d.getUTCDate() + offset)
  return d.toISOString().split('T')[0]
}
const today = dayOffset(0)

// --- Data ---
const PRESETS = [{ days: 7, label: '7 days' }, { days: 30, label: '30 days' }, { days: 90, label: '90 days' }, { days: 365, label: '1 year' }]
const activeDays = ref(30)
const start = ref(dayOffset(-30))
const end = ref(today)
const includeArchived = ref(false)
const data = ref(null)
const error = ref('')
let latestRequest = 0

const setPreset = (days) => {
  activeDays.value = days
  start.value = dayOffset(-days)
  end.value = today
}

const load = async () => {
  if (!start.value || !end.value) return
  const request = ++latestRequest
  const query = new URLSearchParams({ start: start.value, end: end.value, today, include_archived: includeArchived.value })
  try {
    const res = await apiFetch(`/api/overview?${query}`)
    if (request !== latestRequest) return
    if (res.ok) {
      data.value = await res.json()
      error.value = ''
    } else {
      error.value = await errorText(res, 'Could not load the dashboard.')
    }
  } catch (err) {
    if (request === latestRequest) error.value = 'Network error. Could not connect to backend.'
  }
}
watch([start, end, includeArchived], load, { immediate: true })

const totals = computed(() => {
  const t = data.value.totals
  return [
    { label: 'Projects', value: t.projects, note: includeArchived.value ? 'including archived' : 'active' },
    { label: 'Students', value: t.students, note: 'each counted once' },
    { label: 'Logged today', value: t.loggedToday, note: `of ${t.students} students` },
    { label: 'Hours logged', value: t.totalHours.toLocaleString(), note: 'in this period' },
    { label: 'Average attendance', value: `${t.avgAttendance}%`, note: 'in this period' },
    { label: 'Open suggestions', value: t.openSuggestions, note: 'pending or in progress' }
  ]
})

const projectStats = (p) => [
  { label: 'Students', value: p.students },
  { label: 'Teams', value: p.teams },
  { label: 'Logged today', value: `${p.loggedToday} of ${p.students}` },
  { label: 'Hours', value: p.totalHours.toLocaleString() },
  { label: 'Attendance', value: `${p.avgAttendance}%` },
  { label: 'Below 75%', value: p.shortage }
]

const colors = computed(() => Object.fromEntries(data.value.projects.map(p => [p.id, p.color])))

// Daily bars, or weekly ones when a day would be too thin to see
const chart = computed(() => {
  const { projects, trend } = data.value
  const days = Math.round((new Date(end.value) - new Date(start.value)) / 86400000) + 1
  const size = days > 45 ? 7 : 1
  const labels = Array.from({ length: Math.ceil(days / size) }, (_, i) => dayOffset(i * size, start.value))
  const series = Object.fromEntries(projects.map(p => [p.id, labels.map(label => ({ label, hours: 0 }))]))
  for (const { date, hours } of trend) {
    const bucket = Math.floor((new Date(date) - new Date(start.value)) / 86400000 / size)
    for (const [id, h] of Object.entries(hours)) {
      if (series[id]?.[bucket]) series[id][bucket].hours += h
    }
  }
  const max = Math.max(0, ...Object.values(series).flat().map(b => b.hours))
  return { labels, series, max, unit: size === 1 ? 'day' : 'week' }
})

// --- Students table ---
const COLUMNS = [
  { key: 'name', label: 'Name' }, { key: 'rollNumber', label: 'Roll number' },
  { key: 'company', label: 'Project' }, { key: 'team', label: 'Team' },
  { key: 'presentDays', label: 'Days present', numeric: true }, { key: 'totalHours', label: 'Hours', numeric: true },
  { key: 'attendance', label: 'Attendance', numeric: true }, { key: 'lastLogDate', label: 'Last log', numeric: true }
]
const search = ref('')
const projectFilter = ref('')
const teamFilter = ref('')
const attention = ref('')
const sortKey = ref('attendance')
const sortDown = ref(true)

const sortBy = (column) => {
  sortDown.value = sortKey.value === column.key ? !sortDown.value : !!column.numeric
  sortKey.value = column.key
}

const quietSince = dayOffset(-7)
const NEEDS = {
  shortage: s => s.attendance < 75,
  quiet: s => !s.lastLogDate || s.lastLogDate < quietSince,
  today: s => !s.loggedToday
}

const inProject = computed(() => data.value.students.filter(s => !projectFilter.value || s.company === projectFilter.value))
const teamOptions = computed(() => [...new Set(inProject.value.map(s => s.team).filter(Boolean))].sort())
watch(projectFilter, () => { teamFilter.value = '' })

const matching = computed(() => {
  const q = search.value.trim().toLowerCase()
  return inProject.value.filter(s =>
    (!teamFilter.value || s.team === teamFilter.value) &&
    (!q || (s.name || '').toLowerCase().includes(q) || s.rollNumber.toLowerCase().includes(q))
  )
})
const counts = computed(() => Object.fromEntries(Object.entries(NEEDS).map(([k, test]) => [k, matching.value.filter(test).length])))

const rows = computed(() => {
  const list = attention.value ? matching.value.filter(NEEDS[attention.value]) : [...matching.value]
  const direction = sortDown.value ? -1 : 1
  const key = sortKey.value
  return list.sort((a, b) => {
    const x = a[key] ?? '', y = b[key] ?? ''
    return direction * (typeof x === 'number' ? x - y : String(x).localeCompare(String(y)))
  })
})

const exportCSV = () => {
  // A leading = + - or @ would run as a formula in Excel
  const cell = (v) => `"${String(v ?? '').replace(/^([=+\-@])/, "'$1").replace(/"/g, '""')}"`
  const lines = [['Name', 'Roll Number', 'Project', 'Team', 'Days Present', 'Working Days', 'Total Hours', 'Attendance %', 'Last Log']]
  rows.value.forEach(s => lines.push([s.name, s.rollNumber, s.company, s.team || 'Unassigned', s.presentDays, s.workingDays, s.totalHours, s.attendance, s.lastLogDate]))
  const url = URL.createObjectURL(new Blob(['\uFEFF' + lines.map(l => l.map(cell).join(',')).join('\r\n')], { type: 'text/csv;charset=utf-8;' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `All_Projects_Students_${start.value}_to_${end.value}.csv`
  a.click()
  URL.revokeObjectURL(url)
}

// --- Navigation & project form ---
const openProject = (company, student) => {
  authStore.setSelectedCompany(company)
  router.push({ path: '/admin', query: student ? { company, student, start: start.value, end: end.value } : { company } })
}

const formOpen = ref(false)
const editing = ref(null)
const openForm = (project) => {
  editing.value = project
  formOpen.value = true
}
const onSaved = () => {
  formOpen.value = false
  load()
}

const handleLogout = () => {
  authStore.logout()
  router.push('/login')
}
</script>
