export function inr(value: number | null | undefined, decimals = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return 'unavailable'
  return (
    'Rs ' +
    Number(value).toLocaleString('en-IN', {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    })
  )
}

export function num(value: number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return 'unavailable'
  return Number(value).toFixed(decimals)
}

export function pct(value: number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return 'unavailable'
  return `${Number(value).toFixed(decimals)}%`
}

export function score(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return 'unavailable'
  return String(Math.round(Number(value)))
}

export function dateTime(value: string | null | undefined): string {
  if (!value) return 'unavailable'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'unavailable'
  return date.toLocaleString('en-IN', {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function titleCase(value: string | null | undefined): string {
  if (!value) return 'unavailable'
  return value
    .split(/[_\s]+/)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

export function coords(
  latitude: number | null | undefined,
  longitude: number | null | undefined,
): string {
  if (latitude === null || latitude === undefined) return 'no coordinate'
  if (longitude === null || longitude === undefined) return 'no coordinate'
  return `${Number(latitude).toFixed(5)}, ${Number(longitude).toFixed(5)}`
}
