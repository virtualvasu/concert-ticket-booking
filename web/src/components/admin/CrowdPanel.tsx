import { useEffect, useState } from 'react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Progress } from '@/components/ui/progress'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { adminLaunchCrowd, adminPersonas, adminStopCrowd, type Arrival, type CrowdStatus, type Persona, type Sale } from '@/lib/api'

interface Props {
  token: string
  sale: Sale | undefined
  status: CrowdStatus | undefined
  onError: (e: unknown) => void
  onChanged: () => void
}

const ARRIVALS: Record<Arrival, { label: string; spread: number; hint: string }> = {
  rush: { label: 'Everyone at once', spread: 5, hint: 'all buyers hit "join" within the window' },
  waves: { label: 'Three waves', spread: 30, hint: 'bursts of 50 %, 30 % and 20 % across the window' },
  trickle: { label: 'Steady trickle', spread: 60, hint: 'an even stream across the window' },
}

const ACTIVE = new Set(['queued', 'running'])

export function CrowdPanel({ token, sale, status, onError, onChanged }: Props) {
  const [personas, setPersonas] = useState<Persona[]>([])
  const [counts, setCounts] = useState<Record<string, string>>({})
  const [arrival, setArrival] = useState<Arrival>('rush')
  const [spread, setSpread] = useState('5')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    adminPersonas(token)
      .then((ps) => {
        setPersonas(ps)
        setCounts(Object.fromEntries(ps.map((p) => [p.key, String(p.default_count)])))
      })
      .catch(onError)
  }, [token, onError])

  const total = Object.values(counts).reduce((s, v) => s + (Number(v) || 0), 0)
  const active = !!status && ACTIVE.has(status.state)
  const running = sale?.status === 'running'

  const launch = async () => {
    setBusy(true)
    try {
      const body = {
        counts: Object.fromEntries(Object.entries(counts).map(([k, v]) => [k, Number(v) || 0])),
        arrival,
        spread_s: Number(spread) || ARRIVALS[arrival].spread,
      }
      await adminLaunchCrowd(token, body)
      toast.success(`Crowd of ${total} buyers launched`)
      onChanged()
    } catch (e) {
      onError(e)
    } finally {
      setBusy(false)
    }
  }

  const stop = async () => {
    try {
      await adminStopCrowd(token)
      toast.success('Stopping the crowd')
      onChanged()
    } catch (e) {
      onError(e)
    }
  }

  const launched = status?.launched ?? 0
  const pct = status?.total ? Math.round((100 * launched) / status.total) : 0

  return (
    <Card>
      <CardHeader>
        <CardTitle>Crowd simulator</CardTitle>
        <CardDescription>
          Launch many simulated buyers at once. Each persona behaves differently when it reaches the front of the queue.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="divide-y rounded-lg border">
          {personas.map((p) => (
            <div key={p.key} className="flex items-center gap-3 px-3 py-2">
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 font-medium">
                  {p.label}
                  <Badge variant="outline">{p.wants ? `${p.wants} only` : 'any seat'}</Badge>
                </div>
                <p className="text-xs text-muted-foreground">{p.blurb}</p>
              </div>
              <Input
                aria-label={`${p.label} count`}
                data-persona={p.key}
                className="w-20 text-right tabular-nums"
                type="number"
                min={0}
                value={counts[p.key] ?? ''}
                disabled={active}
                onChange={(e) => setCounts((c) => ({ ...c, [p.key]: e.target.value }))}
              />
            </div>
          ))}
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1">
            <Label>Arrival pattern</Label>
            <Select
              value={arrival}
              onValueChange={(v) => {
                const a = v as Arrival
                setArrival(a)
                setSpread(String(ARRIVALS[a].spread))
              }}
            >
              <SelectTrigger className="w-full" aria-label="Arrival pattern">
                <SelectValue>{(v: Arrival) => ARRIVALS[v].label}</SelectValue>
              </SelectTrigger>
              <SelectContent>
                {(Object.keys(ARRIVALS) as Arrival[]).map((a) => (
                  <SelectItem key={a} value={a}>
                    {ARRIVALS[a].label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1">
            <Label htmlFor="spread">Window (seconds)</Label>
            <Input id="spread" type="number" min={1} value={spread} disabled={active} onChange={(e) => setSpread(e.target.value)} />
          </div>
          <p className="col-span-2 text-xs text-muted-foreground">
            {total} buyers, {ARRIVALS[arrival].hint}.
          </p>
        </div>
        {status && status.state !== 'idle' && (
          <div className="space-y-1 text-sm">
            <div className="flex justify-between">
              <span>
                Crowd <span className="font-medium">{status.state}</span>
                {status.sale_id ? ` · sale #${status.sale_id}` : ''}
              </span>
              <span className="tabular-nums text-muted-foreground">
                {launched}/{status.total ?? 0} arrived · {Math.max(0, launched - (status.finished ?? 0))} active
              </span>
            </div>
            <Progress value={pct} />
          </div>
        )}
      </CardContent>
      <CardFooter className="gap-2">
        <Button disabled={busy || active || !running || total < 1} onClick={launch}>
          Launch crowd
        </Button>
        <Button variant="outline" disabled={!active} onClick={stop}>
          Stop crowd
        </Button>
        {!running && <span className="text-xs text-muted-foreground">Start a sale first.</span>}
      </CardFooter>
    </Card>
  )
}
