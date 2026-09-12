import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import {
  useResetSession,
  useSimulate,
  useTranscript,
  describeError,
  keys,
} from '../lib/queries'
import { dateTime } from '../lib/format'
import { Button, Card, Empty, ErrorState, Pill, Spinner } from '../components/ui'

const STAGES = [
  'ask_language',
  'ask_consent',
  'ask_segment',
  'ask_ownership',
  'ask_pincode',
  'ask_roof_area',
  'ask_sanctioned_load',
  'ask_bills',
  'ask_gst',
  'ask_vintage',
  'ask_photo',
  'done',
  'dropped',
  'parked',
]

export default function Qualify() {
  const [phone, setPhone] = useState('919000000101')
  const [draft, setDraft] = useState('')
  const [lastReply, setLastReply] = useState<{
    state: string
    lead_id: string | null
    terminal: boolean
    messages: string[]
  } | null>(null)

  const client = useQueryClient()
  const transcript = useTranscript(phone)
  const simulate = useSimulate()
  const reset = useResetSession()

  useEffect(() => {
    setLastReply(null)
  }, [phone])

  const send = async (text: string) => {
    if (!text.trim()) return
    const reply = await simulate.mutateAsync({ phone, text })
    setLastReply({
      state: reply.state,
      lead_id: reply.lead_id,
      terminal: reply.terminal,
      messages: reply.messages,
    })
    setDraft('')
    client.invalidateQueries({ queryKey: keys.transcript(phone) })
  }

  const startFresh = async () => {
    await reset.mutateAsync(phone)
    setLastReply(null)
    client.invalidateQueries({ queryKey: keys.transcript(phone) })
  }

  const state = lastReply?.state ?? 'not started'
  const stageIndex = STAGES.indexOf(state)

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-lg font-semibold text-slate-100">
          Live qualification funnel
        </h1>
        <Pill tone="blue">POST /api/v1/whatsapp/simulate</Pill>
        <label className="flex items-center gap-2 text-xs text-slate-400">
          phone
          <input
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
            className="w-40 rounded-md border border-ink-600 bg-ink-900 px-2 py-1 text-xs text-slate-100 outline-none focus:border-solar-500"
          />
        </label>
        {simulate.isPending && <Spinner label="driving the engine" />}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_360px]">
        <Card
          title={`Chat with the real state machine, ${phone}`}
          subtitle="Every reply below is produced by the engine's own funnel, not a replay."
          right={
            <Button variant="ghost" onClick={startFresh} disabled={reset.isPending}>
              Reset session
            </Button>
          }
        >
          {transcript.isError && (
            <ErrorState message={describeError(transcript.error)} />
          )}
          {!transcript.isError && (transcript.data?.messages.length ?? 0) === 0 && (
            <Empty>
              No transcript yet. Type a message to start the flow. The first
              reply asks for language.
            </Empty>
          )}
          {(transcript.data?.messages.length ?? 0) > 0 && (
            <ol className="max-h-[46vh] space-y-2 overflow-y-auto pr-1 scrollbar-thin">
              {transcript.data?.messages.map((message, index) => {
                const inbound = message.direction === 'inbound'
                return (
                  <li
                    key={`${message.created_at}-${index}`}
                    className={`flex ${inbound ? 'justify-end' : 'justify-start'}`}
                  >
                    <div
                      className={`max-w-[80%] rounded-lg px-3 py-2 text-sm ${
                        inbound
                          ? 'bg-solar-500/15 text-solar-400'
                          : 'bg-ink-700 text-slate-100'
                      }`}
                    >
                      <div className="mb-0.5 text-[10px] uppercase tracking-wider text-slate-400">
                        {inbound ? 'customer' : 'engine'} | {dateTime(message.created_at)}
                      </div>
                      {message.body}
                    </div>
                  </li>
                )
              })}
            </ol>
          )}

          <form
            className="mt-3 flex gap-2"
            onSubmit={(event) => {
              event.preventDefault()
              void send(draft)
            }}
          >
            <input
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder="1, 302022, 700, skip ..."
              className="flex-1 rounded-md border border-ink-600 bg-ink-900 px-3 py-2 text-sm text-slate-100 outline-none focus:border-solar-500"
            />
            <Button type="submit" disabled={simulate.isPending}>
              Send
            </Button>
          </form>
        </Card>

        <div className="space-y-4">
          <Card title="State machine, visible">
            <ol className="space-y-1">
              {STAGES.map((stage, index) => {
                const active = stage === state
                const passed = stageIndex >= 0 && index < stageIndex
                return (
                  <li
                    key={stage}
                    className={`flex items-center gap-2 rounded px-2 py-1 text-xs ${
                      active
                        ? 'bg-solar-500/15 text-solar-400'
                        : passed
                          ? 'text-slate-400'
                          : 'text-slate-600'
                    }`}
                  >
                    <span
                      className={`h-1.5 w-1.5 rounded-full ${
                        active
                          ? 'bg-solar-400'
                          : passed
                            ? 'bg-quadrant-high'
                            : 'bg-ink-600'
                      }`}
                    />
                    {stage}
                  </li>
                )
              })}
            </ol>
          </Card>

          <Card title="Last reply">
            <dl className="space-y-1.5 text-xs">
              <div className="flex justify-between">
                <dt className="text-slate-400">state</dt>
                <dd className="text-slate-200">{state}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-400">lead id</dt>
                <dd className="text-slate-200">{lastReply?.lead_id ?? 'not created'}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-400">terminal</dt>
                <dd className="text-slate-200">
                  {lastReply ? String(lastReply.terminal) : 'not started'}
                </dd>
              </div>
            </dl>
          </Card>
        </div>
      </div>
    </div>
  )
}
