<template>
  <section class="source-view" data-testid="source-view" aria-label="交付字幕包来源视图">
    <header class="source-head">
      <div>
        <h3>来源视图 · 按交付字幕包追查原片</h3>
        <p class="dispute-banner" data-testid="dispute-context">交付争议核查：只按该字幕包装包清单实际采用的录音和分片补证。</p>
        <p class="page-desc">按包号还原装包实际采用的音轨、来源凭据和缺证分片，并可从分片明细发起补做与领用。</p>
      </div>
      <div class="source-head-actions">
        <button class="btn" type="button" data-testid="back-to-audit" @click="emit('close')">返回审计页</button>
        <button class="btn ghost" type="button" data-testid="reset-demo" @click="resetDemo">重置演示状态</button>
      </div>
    </header>

    <form class="filter-bar source-query" @submit.prevent="loadView">
      <label class="filter-item">
        <span>包号 / 版本</span>
        <input
          v-model="packNo"
          data-testid="pack-no-input"
          aria-label="包号"
          placeholder="按包号检索，如 V2 或 SBPK-0002"
        />
      </label>
      <button class="btn primary" type="submit" data-testid="query-source" title="按包号查询来源">查询</button>
      <button class="btn" type="button" data-testid="quick-V2" @click="queryPack('V2')">查 V2 包</button>
      <button class="btn" type="button" data-testid="quick-V3" @click="queryPack('V3')">查 V3 包</button>
    </form>

    <p v-if="errorMessage" class="error-text" role="alert" data-testid="source-error">{{ errorMessage }}</p>
    <p v-if="noticeMessage" class="notice-text" role="status" data-testid="source-notice">{{ noticeMessage }}</p>

    <template v-if="view">
      <article class="pack-summary" data-testid="pack-summary">
        <div>
          <span class="eyebrow">当前字幕包</span>
          <strong>{{ view.pack_no }}（{{ view.version_label }} / 绑定版本 {{ view.pack.version }}）</strong>
          <p>{{ view.pack.media_source }} · {{ view.pack.media_title }}</p>
        </div>
        <dl>
          <div><dt>节目区间</dt><dd data-testid="program-interval">{{ view.program_interval }}</dd></div>
          <div><dt>争议编号</dt><dd>{{ view.pack.dispute_no || '—' }}</dd></div>
          <div><dt>装包分片</dt><dd>{{ view.pack.total_shards }} 片，仅展示该包实际采用记录</dd></div>
        </dl>
      </article>

      <div class="rule-grid" data-testid="source-rules">
        <span v-for="rule in view.rules" :key="rule" class="rule-chip">{{ rule }}</span>
      </div>

      <div class="source-grid">
        <section class="source-card" data-testid="track-section">
          <div class="card-head">
            <h4>装包音轨</h4>
            <span>共 {{ view.tracks.length }} 条</span>
          </div>
          <div class="table-scroll">
            <table class="data-table" data-testid="audio-track-table">
              <thead>
                <tr>
                  <th>音轨编号</th><th>分片</th><th>录音时间</th><th>来源凭据</th><th>校验</th><th>字节</th><th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="track in view.tracks" :key="track.track_no" :data-testid="`track-row-${track.shard_no}`">
                  <td>{{ track.track_no }}</td>
                  <td>{{ track.shard_label }}<br /><small>{{ track.shard_ref }}</small></td>
                  <td>{{ formatTime(track.recorded_at) }}</td>
                  <td><code>{{ track.source_credential_no }}</code></td>
                  <td><span :class="verificationClass(track.verification_status)">{{ track.verification_status }}</span></td>
                  <td>{{ track.bytes_available ? '字节可取' : '材料不可用' }}</td>
                  <td><button class="link" type="button" :data-testid="`open-track-material-${track.shard_no}`" @click="openMaterial(track.source_credential_no)">打开原片</button></td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section class="source-card" data-testid="missing-section">
          <div class="card-head"><h4>缺证分片</h4><span>{{ view.missing_evidence_shards.length }} 片待处理</span></div>

          <div class="evidence-group missing-check" data-testid="missing-verification">
            <h5>未取得校验（{{ view.missing_verification_shards.length }}）</h5>
            <p class="group-hint">即“缺校验”：只有采集/装包状态，未取得校验结论或校验和回执。</p>
            <div v-for="shard in view.missing_verification_shards" :key="`miss-${shard.shard_no}`" class="shard-row" :data-testid="`shard-${shard.shard_no}`" data-evidence-row="missing-verification" :data-shard-no="shard.shard_no" :data-shard-ref="shard.shard_ref">
              <div class="shard-main">
                <strong>{{ shard.shard_label }}</strong>
                <code>{{ shard.shard_ref }} / {{ shard.shard_code }}</code>
                <span>{{ shard.start_second }}–{{ shard.end_second }} 秒</span>
                <span class="status-badge warn">{{ shard.verification_status }}</span>
              </div>
              <div class="shard-actions">
                <button class="btn" type="button" :data-testid="`detail-${shard.shard_no}`" @click="selectedShardNo = shard.shard_no">明细</button>
                <button class="btn" type="button" :data-testid="`quick-rework-shard-${shard.shard_no}`" @click="createRework(shard.shard_no)">快速补做</button>
              </div>
            </div>
          </div>

          <div class="evidence-group failed-check" data-testid="failed-verification">
            <h5>明确失败（{{ view.failed_verification_shards.length }}）</h5>
            <p class="group-hint">已取得校验回执，但结论为校验不符/明确失败。</p>
            <div v-for="shard in view.failed_verification_shards" :key="`fail-${shard.shard_no}`" class="shard-row" :data-testid="`shard-${shard.shard_no}`" data-evidence-row="failed-verification" :data-shard-no="shard.shard_no" :data-shard-ref="shard.shard_ref">
              <div class="shard-main">
                <strong>{{ shard.shard_label }}</strong>
                <code>{{ shard.shard_ref }} / {{ shard.shard_code }}</code>
                <span>{{ shard.start_second }}–{{ shard.end_second }} 秒</span>
                <span class="status-badge danger">{{ shard.verification_status }}</span>
              </div>
              <div class="shard-actions">
                <button class="btn" type="button" :data-testid="`detail-${shard.shard_no}`" @click="selectedShardNo = shard.shard_no">明细</button>
                <button class="btn" type="button" :data-testid="`status-only-rework-${shard.shard_no}`" @click="createRework(shard.shard_no, { bytes_unavailable: true })">只收到状态方式补做</button>
                <button class="btn" type="button" :data-testid="`quick-rework-shard-${shard.shard_no}`" @click="createRework(shard.shard_no)">快速补做</button>
              </div>
            </div>
          </div>
        </section>
      </div>

      <section v-if="selectedShard" class="source-card detail-card" data-testid="shard-detail">
        <div class="card-head">
          <h4>{{ selectedShard.shard_label }}明细 · {{ selectedShard.shard_ref }}</h4>
          <button class="link" type="button" @click="selectedShardNo = null">关闭明细</button>
        </div>
        <dl class="detail-grid">
          <div><dt>装包采用</dt><dd>{{ selectedShard.adopted_by_pack ? '是，V2 装包清单实际采用' : '否' }}</dd></div>
          <div><dt>装包录音</dt><dd><code>{{ selectedShard.recording_no }}</code></dd></div>
          <div><dt>服务端来源凭据</dt><dd><code>{{ selectedShard.source_credential_no }}</code></dd></div>
          <div><dt>采集回执</dt><dd>{{ selectedShard.capture_receipt_no || '未取得' }}</dd></div>
          <div><dt>校验状态</dt><dd>{{ selectedShard.verification_status }}</dd></div>
          <div><dt>校验和</dt><dd><code>{{ selectedShard.checksum || '未取得' }}</code></dd></div>
        </dl>
        <div v-if="selectedShard.two_recordings" class="comparison" data-testid="two-recordings">
          <strong>两份录音核对：</strong>{{ selectedShard.two_recordings.summary }}
          <ul>
            <li v-for="recording in selectedShard.recordings" :key="recording.recording_no + recording.kind">
              {{ recording.kind }}：<code>{{ recording.recording_no }}</code>，录音时间 {{ formatTime(recording.recorded_at) }}，
              {{ recording.verification_status }}，节目区间内：{{ recording.interval_valid ? '是' : '否' }}
            </li>
          </ul>
        </div>
        <div class="page-actions">
          <button
            class="btn primary"
            type="button"
            :data-testid="`rework-shard-${selectedShard.shard_no}`"
            data-action="create-redelivery"
            :data-shard-no="selectedShard.shard_no"
            :data-shard-ref="selectedShard.shard_ref"
            @click="createRework(selectedShard.shard_no)"
          >
            发起补做
          </button>
          <button class="btn" type="button" data-testid="detail-open-original" @click="openMaterial(selectedShard.source_credential_no)">打开该片原片</button>
        </div>
      </section>

      <section class="source-card" data-testid="source-credentials-section">
        <div class="card-head"><h4>服务端来源凭据（按装包所用录音出具）</h4><span>{{ view.source_credentials.length }} 份</span></div>
        <div class="credential-grid">
          <article v-for="credential in view.source_credentials.slice(0, 8)" :key="credential.credential_no" class="credential-card" :data-testid="`credential-${credential.shard_no}`">
            <strong>第{{ credential.shard_no }}片</strong>
            <code>{{ credential.credential_no }}</code>
            <span>{{ credential.recording_no }}</span>
            <span>{{ formatTime(credential.recorded_at) }}</span>
            <button class="link" type="button" @click="openMaterial(credential.credential_no)">查看凭据/原片</button>
          </article>
        </div>
      </section>

      <section class="source-card claim-area" data-testid="claim-area">
        <div class="card-head"><h4>补做重投</h4><span>重投开出后可由下一轮转写领取</span></div>
        <h5 class="claim-zone-title" data-testid="claim-zone-title">领用区</h5>

        <div v-if="!activeRework" class="empty-state" data-testid="claim-empty">请先在上方缺证分片中选择第 4 片并“发起补做”。</div>

        <article v-else class="rework-panel" :data-testid="`rework-${activeRework.shard_no}`">
          <div class="rework-head">
            <div>
              <strong>{{ activeRework.redelivery_no }}</strong>
              <span>{{ activeRework.shard_label }} · {{ activeRework.shard_ref }}</span>
              <span class="status-badge" :class="activeRework.claimed ? 'info' : 'success'">{{ activeRework.status }}</span>
              <span v-if="activeRework.claimable" class="status-badge success" data-testid="claimable-badge">可领取</span>
            </div>
            <div class="page-actions">
              <button v-if="!activeRework.claimed" class="btn primary" type="button" data-testid="claim-redelivery" @click="claimRework">领取 / 领用重投</button>
              <button v-if="activeRework.claimed" class="btn" type="button" data-testid="report-late-receipt" @click="reportLateReceipt">补报迟到的原采集凭据</button>
              <button v-if="activeRework.claimed && !activeRework.settled" class="btn primary" type="button" data-testid="settle-redelivery" @click="settleRework">结算</button>
              <button v-if="activeClaim" class="btn ghost" type="button" data-testid="simulate-bytes-unavailable" @click="makeClaimBytesUnavailable">模拟只收到状态、字节不可取</button>
            </div>
          </div>

          <dl class="detail-grid">
            <div><dt>失败原因</dt><dd>{{ activeRework.failure_reason }}</dd></div>
            <div><dt>装包来源凭据</dt><dd><code>{{ activeRework.source_credential_no }}</code></dd></div>
            <div><dt>重投可领材料</dt><dd><code>{{ activeRework.claimable_material_no }}</code> / {{ activeRework.offered_recording_no }}</dd></div>
            <div v-if="activeRework.claim_no"><dt>领用回执</dt><dd data-testid="claim-receipt-no"><code>{{ activeRework.usage_receipt_no }}</code>（领取单 {{ activeRework.claim_no }}）</dd></div>
          </dl>

          <div v-if="activeClaim" class="claim-receipt" data-testid="claim-receipt">
            <h5>下一轮转写领用回执核对</h5>
            <p class="group-hint">本领用回执用于核对下一轮转写实际拿到了哪一份录音/材料。</p>
            <dl class="detail-grid">
              <div><dt>转写任务</dt><dd>{{ activeClaim.transcribe_task_no }}</dd></div>
              <div><dt>领用方</dt><dd>{{ activeClaim.claimer }}</dd></div>
              <div><dt>实际拿到的凭据</dt><dd data-testid="actual-material"><code>{{ activeClaim.actual_material_no }}</code></dd></div>
              <div><dt>实际拿到的录音</dt><dd data-testid="actual-recording">{{ activeClaim.actual_recording_no }}（{{ formatTime(activeClaim.actual_recorded_at) }}）</dd></div>
            </dl>
            <p v-if="claimUnavailable || claimByteError" class="material-unavailable" data-testid="material-unavailable">
              材料不可用：领用回执只收到状态，实际字节取不到。<span v-if="claimByteError">{{ claimByteError }}</span>
            </p>
            <p v-else class="material-available" data-testid="material-available">领用回执与字节材料一致，可打开实际材料核对。</p>
            <button class="btn" type="button" data-testid="open-claimed-material" @click="openMaterial(activeClaim.actual_material_no)">打开领用实际拿到的材料</button>
          </div>
        </article>
      </section>

      <section v-if="settlement" class="source-card settlement-panel" data-testid="settlement-panel">
        <div class="card-head"><h4>结算完成 · 返回审计页核对</h4><span>{{ settlement.settlement_no }}</span></div>
        <p>{{ noticeMessage || settlement.message }}</p>
        <div class="settlement-actions">
          <button class="btn primary" type="button" data-testid="open-v2-original" @click="openMaterial(settlement.v2_original_credential_no)">打开 V2 用过的原片</button>
          <button class="btn" type="button" data-testid="verify-claim-receipt" @click="scrollToClaim">随下一轮转写领用回执核对实际副本</button>
        </div>
        <div v-if="settlement.time_comparison" class="comparison">
          <strong>结算核对：</strong>{{ settlement.time_comparison.summary }}
        </div>
      </section>

      <section class="source-card" data-testid="receipt-section">
        <div class="card-head"><h4>采集回执与适用性</h4><span>同一回执重复补报只计一份；跨版本补采不能补旧包证据</span></div>
        <div class="table-scroll">
          <table class="data-table" data-testid="receipt-table">
            <thead><tr><th>回执编号</th><th>批次</th><th>分片</th><th>适用包</th><th>校验</th><th>份数/次数</th><th>结论</th><th>操作</th></tr></thead>
            <tbody>
              <tr v-for="receipt in view.receipts" :key="receipt.receipt_no" :data-eligible="String(receipt.eligible_for_requested_pack)" :data-testid="`receipt-row-${receipt.receipt_no}`">
                <td><code>{{ receipt.receipt_no }}</code></td>
                <td>{{ receipt.batch }}</td>
                <td>{{ receipt.shard_ref || receipt.shard_no || '—' }}</td>
                <td>{{ receipt.pack_no }}<br /><small>{{ receipt.eligible_for_requested_pack ? '可用于当前包' : '不可用于当前包' }}</small></td>
                <td>{{ receipt.verification_status }}</td>
                <td><span data-testid="receipt-count">有效 {{ receipt.report_count ?? 1 }} 份 / 补报 {{ receipt.attempt_count ?? 1 }} 次</span></td>
                <td>{{ receipt.current_pack_reason || receipt.reason || '适用' }}</td>
                <td class="row-actions">
                  <button class="link" type="button" :data-testid="`duplicate-receipt-${receipt.receipt_no}`" @click="duplicateReceipt(receipt)">同一回执再报一次</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>

    <div v-if="selectedMaterial" class="modal-backdrop" data-testid="material-modal" @click.self="selectedMaterial = null">
      <div class="modal material-modal" role="dialog" aria-modal="true" aria-label="原片材料明细">
        <h3 data-testid="material-title">原片 / 来源材料</h3>
        <dl class="detail-grid">
          <div><dt>材料凭据</dt><dd><code>{{ selectedMaterial.credential_no }}</code></dd></div>
          <div><dt>录音编号</dt><dd>{{ selectedMaterial.recording_no }}</dd></div>
          <div><dt>类型</dt><dd>{{ selectedMaterial.kind }}</dd></div>
          <div><dt>录音时间</dt><dd>{{ formatTime(selectedMaterial.recorded_at) }}</dd></div>
          <div><dt>节目区间</dt><dd>{{ selectedMaterial.program_start }} ~ {{ selectedMaterial.program_end }}</dd></div>
          <div><dt>校验状态</dt><dd>{{ selectedMaterial.verification_status }}</dd></div>
          <div><dt>校验和</dt><dd><code>{{ selectedMaterial.checksum || '未取得' }}</code></dd></div>
        </dl>

        <div v-if="byteLoading" class="byte-state">正在确认材料字节…</div>
        <div v-else-if="byteError || selectedMaterial.bytes_available === false" class="material-unavailable" data-testid="material-detail-unavailable">
          材料不可用：只收到状态而取不到字节。<span v-if="byteError">{{ byteError }}</span>
        </div>
        <div v-else class="byte-available">
          <audio controls preload="metadata" :src="byteUrl(selectedMaterial.credential_no)" data-testid="material-audio" @error="onAudioError" />
          <a class="btn" :href="byteUrl(selectedMaterial.credential_no)" target="_blank" rel="noreferrer" data-testid="open-material-bytes">打开/下载字节</a>
        </div>

        <div class="page-actions">
          <button class="btn" type="button" @click="selectedMaterial = null">关闭</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import { sourceMaterialBytesUrl, sourceTraceGet, sourceTracePost } from '@/api/backend-service'

type TraceRow = Record<string, any>

const props = defineProps<{ initialPack?: string }>()
const emit = defineEmits<{ close: [] }>()

const packNo = ref(props.initialPack || 'V2')
const view = ref<TraceRow | null>(null)
const settlement = ref<TraceRow | null>(null)
const noticeMessage = ref('')
const errorMessage = ref('')
const selectedShardNo = ref<number | null>(4)
const selectedMaterial = ref<TraceRow | null>(null)
const byteLoading = ref(false)
const byteError = ref('')
const claimByteError = ref('')

const selectedShard = computed<TraceRow | null>(() => {
  if (!view.value || selectedShardNo.value === null) return null
  return view.value.shards.find((item: TraceRow) => item.shard_no === selectedShardNo.value) ?? null
})

const activeRework = computed<TraceRow | null>(() => {
  if (!view.value?.redeliveries?.length) return null
  return view.value.redeliveries[view.value.redeliveries.length - 1]
})

const activeClaim = computed<TraceRow | null>(() => view.value?.claim_area?.active_claim ?? null)
const claimUnavailable = computed(() => {
  if (!activeClaim.value) return false
  return activeClaim.value.bytes_available === false || activeClaim.value.byte_status === '材料不可用' || Boolean(view.value?.claim_area?.material_unavailable)
})

watch(
  () => activeClaim.value?.actual_material_no,
  async (materialNo) => {
    claimByteError.value = ''
    if (!materialNo || claimUnavailable.value) return
    try {
      const response = await fetch(byteUrl(String(materialNo)))
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}))
        claimByteError.value = String(payload.message ?? `字节接口返回 ${response.status}`)
      }
    } catch (error) {
      claimByteError.value = error instanceof Error ? error.message : '字节请求被中断'
    }
  },
  { immediate: true },
)

function formatTime(value?: string): string {
  if (!value) return '—'
  return value.replace('T', ' ').replace('+08:00', '')
}

function verificationClass(status: string): string {
  if (status === '校验通过') return 'status-badge success'
  if (status === '明确失败' || status === '校验不符') return 'status-badge danger'
  return 'status-badge warn'
}

function byteUrl(materialNo: string): string {
  return sourceMaterialBytesUrl(materialNo)
}

async function loadView(): Promise<void> {
  errorMessage.value = ''
  noticeMessage.value = ''
  try {
    const body = await sourceTraceGet(`/api/source-trace/packs/${encodeURIComponent(packNo.value || 'V2')}`)
    view.value = (body.data ?? body.view) as TraceRow
    settlement.value = (view.value.latest_settlement ?? null) as TraceRow | null
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '来源视图读取失败'
  }
}

function queryPack(pack: string): void {
  packNo.value = pack
  settlement.value = null
  void loadView()
}

async function createRework(shardNo: number, extra: Record<string, unknown> = {}): Promise<void> {
  errorMessage.value = ''
  noticeMessage.value = ''
  try {
    const body = await sourceTracePost(
      `/api/source-trace/packs/${encodeURIComponent(packNo.value)}/shards/${shardNo}/rework`,
      extra,
    )
    noticeMessage.value = String(body.message ?? '补做重投已开出')
    selectedShardNo.value = shardNo
    await loadView()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '发起补做失败'
  }
}

async function claimRework(): Promise<void> {
  if (!activeRework.value) return
  try {
    const body = await sourceTracePost(`/api/source-trace/redeliveries/${activeRework.value.redelivery_no}/claim`, {})
    noticeMessage.value = String(body.message ?? '重投已领取')
    await loadView()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '领取失败'
  }
}

async function reportLateReceipt(): Promise<void> {
  if (!activeRework.value) return
  try {
    const body = await sourceTracePost(`/api/source-trace/redeliveries/${activeRework.value.redelivery_no}/late-receipt`, {})
    noticeMessage.value = String(body.message ?? '迟到凭据已补报')
    await loadView()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '迟到凭据补报失败'
  }
}

async function settleRework(): Promise<void> {
  if (!activeRework.value) return
  try {
    const body = await sourceTracePost(`/api/source-trace/redeliveries/${activeRework.value.redelivery_no}/settle`, {})
    settlement.value = (body.settlement ?? body.entry) as TraceRow
    noticeMessage.value = String(body.message ?? '结算完成')
    await loadView()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '结算失败'
  }
}

async function duplicateReceipt(receipt: TraceRow): Promise<void> {
  try {
    const body = await sourceTracePost('/api/source-trace/capture-receipts', {
      ...receipt,
      pack_no: view.value?.pack_no ?? packNo.value,
      requested_pack_no: view.value?.pack_no ?? packNo.value,
    })
    noticeMessage.value = String(body.message ?? '同一回执只计一份')
    await loadView()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '重复补报失败'
  }
}

async function makeClaimBytesUnavailable(): Promise<void> {
  if (!activeClaim.value) return
  const materialNo = String(activeClaim.value.actual_material_no)
  try {
    await sourceTracePost(`/api/source-trace/materials/${encodeURIComponent(materialNo)}/availability`, {
      bytes_available: false,
    })
    noticeMessage.value = '已模拟“只收到状态、取不到字节”，领用区显示材料不可用。'
    await loadView()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '材料状态更新失败'
  }
}

async function openMaterial(materialNo: string): Promise<void> {
  byteError.value = ''
  selectedMaterial.value = { credential_no: materialNo }
  byteLoading.value = true
  try {
    const body = await sourceTraceGet(`/api/source-trace/materials/${encodeURIComponent(materialNo)}`)
    selectedMaterial.value = (body.material ?? body.data) as TraceRow
    const response = await fetch(byteUrl(materialNo))
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      byteError.value = String(payload.message ?? `字节接口返回 ${response.status}`)
      if (selectedMaterial.value) selectedMaterial.value.bytes_available = false
    }
  } catch (error) {
    byteError.value = error instanceof Error ? error.message : '字节请求失败'
    if (selectedMaterial.value) selectedMaterial.value.bytes_available = false
  } finally {
    byteLoading.value = false
  }
}

function onAudioError(): void {
  byteError.value = '浏览器未能取到材料字节'
  if (selectedMaterial.value) selectedMaterial.value.bytes_available = false
}

function scrollToClaim(): void {
  document.querySelector('[data-testid="claim-receipt"]')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

async function resetDemo(): Promise<void> {
  await sourceTracePost('/api/source-trace/reset', {})
  settlement.value = null
  noticeMessage.value = '演示状态已重置'
  await loadView()
}

onMounted(loadView)
</script>

<style scoped>
.source-view { display: flex; flex-direction: column; gap: 12px; }
.source-head { display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; }
.source-head h3 { margin: 8px 0 4px; font-size: 20px; }
.dispute-banner { margin: 0 0 4px; color: #b42318; background: #fef3f2; border: 1px solid #fecdca; border-radius: 6px; padding: 6px 10px; font-size: 13px; display: inline-block; }
.source-head-actions { display: flex; gap: 8px; flex-shrink: 0; }
.source-query { background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 12px; margin: 0; }
.notice-text { background: #ecfdf3; border: 1px solid #abefc6; color: #067647; padding: 8px 12px; border-radius: 6px; margin: 0; }
.pack-summary { background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 14px 16px; display: flex; justify-content: space-between; gap: 18px; flex-wrap: wrap; }
.pack-summary h4, .source-card h4 { margin: 0 0 8px; }
.pack-summary p { color: var(--muted); margin: 4px 0 0; font-size: 13px; }
.pack-summary dl, .detail-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 8px 18px; margin: 0; }
.pack-summary dt, .detail-grid dt { color: var(--muted); font-size: 12px; }
.pack-summary dd, .detail-grid dd { margin: 2px 0 0; font-size: 13px; }
.eyebrow { color: var(--brand); font-size: 12px; }
.rule-grid { display: flex; flex-wrap: wrap; gap: 8px; }
.rule-chip { background: #eff6ff; border: 1px solid #bfdbfe; color: #1d4ed8; border-radius: 999px; padding: 4px 10px; font-size: 12px; }
.source-grid { display: grid; grid-template-columns: minmax(420px, 1.2fr) minmax(360px, .8fr); gap: 12px; align-items: start; }
.source-card { background: #fff; border: 1px solid var(--border); border-radius: 8px; padding: 12px; }
.card-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 10px; }
.card-head span { color: var(--muted); font-size: 12px; }
.table-scroll { overflow: auto; max-height: 420px; border: 1px solid #edf0f4; border-radius: 6px; }
.table-scroll .data-table { border: 0; }
.evidence-group { border: 1px solid var(--border); border-radius: 8px; padding: 10px; margin-bottom: 10px; }
.evidence-group h5 { margin: 0 0 4px; font-size: 14px; }
.group-hint { color: var(--muted); font-size: 12px; margin: 0 0 8px; }
.missing-check { background: #fffaeb; border-color: #fedf89; }
.failed-check { background: #fef3f2; border-color: #fecdca; }
.shard-row { display: flex; justify-content: space-between; gap: 8px; align-items: center; padding: 8px; border-top: 1px dashed var(--border); flex-wrap: wrap; }
.shard-main { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 13px; }
.shard-main code, .detail-grid code, .credential-card code { font-size: 12px; color: #344054; }
.shard-actions { display: flex; gap: 6px; flex-wrap: wrap; }
.status-badge { border-radius: 999px; padding: 2px 8px; font-size: 12px; background: #f2f4f7; color: #344054; white-space: nowrap; }
.status-badge.success { background: #ecfdf3; color: #067647; }
.status-badge.warn { background: #fffaeb; color: #b54708; }
.status-badge.danger { background: #fef3f2; color: #b42318; }
.status-badge.info { background: #eff8ff; color: #175cd3; }
.detail-card, .claim-area, #receipt-section { margin-top: 0; }
.comparison { background: #f8fafc; border-left: 3px solid var(--brand); padding: 8px 10px; border-radius: 4px; font-size: 13px; margin-top: 10px; }
.comparison ul { margin: 8px 0 0; padding-left: 18px; }
.credential-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 8px; }
.credential-card { border: 1px solid var(--border); border-radius: 6px; padding: 8px; display: flex; flex-direction: column; gap: 4px; font-size: 12px; }
.claim-area { border-color: #bfdbfe; box-shadow: 0 0 0 2px rgb(31 111 235 / 6%); }
.claim-zone-title { margin: 0 0 10px; font-size: 14px; }
.rework-panel { border: 1px solid var(--border); border-radius: 8px; padding: 10px; }
.rework-head { display: flex; justify-content: space-between; gap: 10px; align-items: flex-start; flex-wrap: wrap; margin-bottom: 10px; }
.rework-head > div:first-child { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.claim-receipt { margin-top: 10px; padding: 10px; background: #f8fafc; border-radius: 8px; }
.material-unavailable { color: #b42318; background: #fef3f2; border: 1px solid #fecdca; border-radius: 6px; padding: 8px 10px; font-weight: 600; }
.material-available { color: #067647; background: #ecfdf3; border-radius: 6px; padding: 8px 10px; }
.settlement-panel { border-color: #abefc6; background: #f6fef9; }
.settlement-actions { display: flex; gap: 8px; flex-wrap: wrap; margin: 10px 0; }
.material-modal { width: min(760px, 100%); }
.byte-available { display: flex; flex-direction: column; gap: 10px; align-items: flex-start; margin: 12px 0; }
.byte-available audio { width: 100%; }
.byte-state { color: var(--muted); padding: 12px 0; }
@media (max-width: 1100px) { .source-grid { grid-template-columns: 1fr; } }
</style>
