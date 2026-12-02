import { useMemo } from 'react'
import { Bar, BarChart, CartesianGrid, Scatter, ScatterChart, XAxis, YAxis, ZAxis } from 'recharts'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { ChartContainer, ChartLegend, ChartLegendContent, ChartTooltip, ChartTooltipContent, type ChartConfig } from '@/components/ui/chart'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import type { CrowdResults as Results, Sale } from '@/lib/api'

// Booked shades run from dark (best seats) to light; the rest are the reasons a buyer left empty-handed.
const BOOKED_SHADES = ['#166534', '#22c55e', '#86efac', '#bbf7d0']
const OTHER: Record<string, { label: string; color: string }> = {
  hold_expired: { label: 'Hold expired', color: '#f59e0b' },
  payment_failed: { label: 'Payment failed', color: '#dc2626' },
  sold_out: { label: 'Sold out', color: '#94a3b8' },
  sale_stopped: { label: 'Sale stopped', color: '#64748b' },
  in_progress: { label: 'Still in queue', color: '#3b82f6' },
}

const STRIP = {
  booked: { label: 'Got a seat', color: '#16a34a' },
  waiting: { label: 'Still in queue', color: '#3b82f6' },
  none: { label: 'No seat', color: '#cbd5e1' },
} satisfies ChartConfig

const keyOf = (outcome: string) => outcome.replace(':', '_')

export function CrowdResults({ results, sale }: { results: Results | null | undefined; sale: Sale | undefined }) {
  const view = useMemo(() => {
    if (!results || results.groups.length === 0) return null
    const sections = sale?.sections.map((s) => s.name) ?? []
    const seen = new Set(results.groups.flatMap((g) => Object.keys(g.outcomes)))
    for (const o of seen) if (o.startsWith('booked:') && !sections.includes(o.slice(7))) sections.push(o.slice(7))

    const config: ChartConfig = {}
    sections.forEach((s, i) => {
      if (seen.has(`booked:${s}`)) config[keyOf(`booked:${s}`)] = { label: `Booked ${s}`, color: BOOKED_SHADES[Math.min(i, 3)] }
    })
    for (const [k, v] of Object.entries(OTHER)) if (seen.has(k)) config[k] = v

    const bars = results.groups.map((g) => ({
      label: g.label,
      ...Object.fromEntries(Object.entries(g.outcomes).map(([o, n]) => [keyOf(o), n])),
    }))

    const labels = results.groups.map((g) => g.label)
    const row = Object.fromEntries(results.groups.map((g, i) => [g.key, i]))
    const strip: Record<keyof typeof STRIP, { pos: number; y: number; label: string }[]> = { booked: [], waiting: [], none: [] }
    for (const p of results.points) {
      const kind = p.outcome.startsWith('booked:') ? 'booked' : p.outcome === 'in_progress' ? 'waiting' : 'none'
      // deterministic jitter so dots in one row don't sit on top of each other
      const jitter = (((p.pos * 2654435761) % 1000) / 1000 - 0.5) * 0.5
      strip[kind].push({ pos: p.pos, y: row[p.persona] + jitter, label: labels[row[p.persona]] })
    }
    return { config, bars, labels, strip, sections }
  }, [results, sale])

  if (!view || !results) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Ticket distribution by persona</CardTitle>
          <CardDescription>Launch a crowd to see who gets which tickets.</CardDescription>
        </CardHeader>
      </Card>
    )
  }

  const height = Math.max(220, 44 * view.labels.length + 60)
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Ticket distribution by persona</CardTitle>
          <CardDescription>Sale #{results.sale_id} ({results.mode}) · what happened to each buyer</CardDescription>
        </CardHeader>
        <CardContent>
          <ChartContainer config={view.config} className="w-full" style={{ height }}>
            <BarChart data={view.bars} layout="vertical" margin={{ left: 8, right: 8 }}>
              <CartesianGrid horizontal={false} />
              <XAxis type="number" allowDecimals={false} />
              <YAxis type="category" dataKey="label" width={118} tickLine={false} />
              <ChartTooltip content={<ChartTooltipContent />} />
              <ChartLegend content={<ChartLegendContent />} itemSorter={null} />
              {Object.keys(view.config).map((k) => (
                <Bar key={k} dataKey={k} stackId="o" fill={`var(--color-${k})`} isAnimationActive={false} />
              ))}
            </BarChart>
          </ChartContainer>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Place in queue vs. outcome</CardTitle>
          <CardDescription>One dot per buyer, by join order. Seats go to the front of each line first.</CardDescription>
        </CardHeader>
        <CardContent>
          <ChartContainer config={STRIP} className="w-full" style={{ height }}>
            <ScatterChart margin={{ left: 8, right: 8 }}>
              <CartesianGrid horizontal={false} />
              <XAxis type="number" dataKey="pos" name="Place in queue" allowDecimals={false} domain={[0, 'dataMax']} />
              <YAxis
                type="number"
                dataKey="y"
                width={118}
                reversed
                domain={[-0.5, view.labels.length - 0.5]}
                ticks={view.labels.map((_, i) => i)}
                tickFormatter={(i: number) => view.labels[i] ?? ''}
                tickLine={false}
              />
              <ZAxis range={[14, 14]} />
              <ChartLegend content={<ChartLegendContent />} itemSorter={null} />
              {(Object.keys(STRIP) as (keyof typeof STRIP)[]).map((k) => (
                <Scatter key={k} name={k} data={view.strip[k]} fill={`var(--color-${k})`} isAnimationActive={false} />
              ))}
            </ScatterChart>
          </ChartContainer>
        </CardContent>
      </Card>
      <Card className="lg:col-span-2">
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Persona</TableHead>
                <TableHead>Wants</TableHead>
                <TableHead className="text-right">Buyers</TableHead>
                {view.sections.map((s) => (
                  <TableHead key={s} className="text-right">
                    {s}
                  </TableHead>
                ))}
                <TableHead className="text-right">Got a seat</TableHead>
                <TableHead className="text-right">Hold expired</TableHead>
                <TableHead className="text-right">Payment failed</TableHead>
                <TableHead className="text-right">Median wait</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {results.groups.map((g) => (
                <TableRow key={g.key}>
                  <TableCell className="font-medium">{g.label}</TableCell>
                  <TableCell>{g.wants ?? 'any'}</TableCell>
                  <TableCell className="text-right tabular-nums">{g.users}</TableCell>
                  {view.sections.map((s) => (
                    <TableCell key={s} className="text-right tabular-nums">
                      {g.outcomes[`booked:${s}`] ?? 0}
                    </TableCell>
                  ))}
                  <TableCell className="text-right tabular-nums">
                    {g.booked} ({Math.round((100 * g.booked) / g.users)} %)
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{g.outcomes.hold_expired ?? 0}</TableCell>
                  <TableCell className="text-right tabular-nums">{g.outcomes.payment_failed ?? 0}</TableCell>
                  <TableCell className="text-right tabular-nums">{g.wait_p50 === null ? '–' : `${g.wait_p50.toFixed(1)} s`}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  )
}
