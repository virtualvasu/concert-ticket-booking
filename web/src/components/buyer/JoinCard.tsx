import { useState } from 'react'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { CONCERT, rupees } from '@/lib/concert'
import { cn } from '@/lib/utils'
import type { Sale } from '@/lib/api'

interface Props {
  sale: Sale | undefined
  noSale: boolean
  busy: boolean
  onJoin: (name: string, section?: string) => void
}

export function JoinCard({ sale, noSale, busy, onJoin }: Props) {
  const [name, setName] = useState('')
  const [section, setSection] = useState<string | undefined>(undefined)
  const baseline = sale?.mode === 'baseline'
  const running = sale?.status === 'running'
  const left = sale ? sale.seats.AVAILABLE + sale.seats.LOCKED + sale.seats.HELD : 0
  // bucket mode: a ticket type must be picked before joining
  const needsType = !baseline && (sale?.sections.length ?? 0) > 0
  const ready = running && !!name.trim() && !busy && (!needsType || !!section)
  const submit = () => ready && onJoin(name.trim(), baseline ? undefined : section)

  let blocked: string | null = null
  if (noSale) blocked = 'No sale has been created yet.'
  else if (sale && sale.status === 'idle') blocked = 'The sale has not started yet. Check back soon.'
  else if (sale && sale.status === 'ended') {
    blocked = sale.end_reason === 'sold_out' ? 'This concert is sold out.' : 'This sale has ended.'
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-2xl">{CONCERT.name}</CardTitle>
        <CardDescription>{CONCERT.date}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {sale ? (
          <p className="text-sm text-muted-foreground">
            <span className="text-2xl font-semibold text-foreground">{left}</span> of {sale.seats.total} seats left
          </p>
        ) : noSale ? null : (
          <Skeleton className="h-8 w-40" />
        )}
        {!baseline && sale && sale.sections.length > 0 && (
          <div className="space-y-2">
            <Label>Ticket type</Label>
            <div className="grid grid-cols-3 gap-2">
              {sale.sections.map((t) => {
                const selected = section === t.name
                const soldOut = t.left === 0
                return (
                  <button
                    key={t.name}
                    type="button"
                    disabled={!running || soldOut}
                    onClick={() => setSection(t.name)}
                    className={cn(
                      'rounded-lg border p-3 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-50',
                      selected ? 'border-primary bg-primary/5 ring-2 ring-primary' : 'hover:bg-muted',
                    )}
                  >
                    <div className="text-sm font-semibold">{t.name}</div>
                    <div className="text-base font-bold tabular-nums">{rupees(t.price)}</div>
                    <div className="text-xs text-muted-foreground tabular-nums">
                      {soldOut ? 'Sold out' : `${t.left} left`}
                    </div>
                  </button>
                )
              })}
            </div>
          </div>
        )}
        <div className="space-y-2">
          <Label htmlFor="name">Your name</Label>
          <Input
            id="name"
            value={name}
            maxLength={200}
            placeholder="e.g. Asha"
            disabled={!running}
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && submit()}
          />
        </div>
        {blocked && (
          <Alert>
            <AlertDescription>{blocked}</AlertDescription>
          </Alert>
        )}
      </CardContent>
      <CardFooter>
        <Button
          className="w-full"
          size="lg"
          disabled={!ready}
          onClick={submit}
        >
          {baseline ? 'Enter sale' : needsType && !section ? 'Pick a ticket type' : `Join the queue for ${section ?? 'a seat'}`}
        </Button>
      </CardFooter>
    </Card>
  )
}
