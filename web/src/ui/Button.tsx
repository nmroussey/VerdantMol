import type { ButtonHTMLAttributes } from 'react'

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'
type Size = 'sm' | 'md'

const look: Record<Variant, string> = {
  primary: 'bg-forest text-white border border-transparent hover:brightness-110',
  secondary: 'bg-card-raised text-ink border border-line-strong hover:border-leaf',
  ghost: 'bg-transparent text-ink-soft border border-line hover:text-ink hover:border-line-strong',
  danger: 'bg-alert-wash text-alert-ink border border-[#5a2626] hover:brightness-125',
}

const scale: Record<Size, string> = {
  sm: 'px-2 py-[3px] text-[12px] rounded-md',
  md: 'px-[14px] py-[7px] text-[13px] rounded-lg',
}

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant
  size?: Size
}

/** VerdantMol button: green primary actions, outlined secondary ones. */
export function Button({
  variant = 'primary',
  size = 'md',
  className = '',
  type = 'button',
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center gap-1.5 font-medium transition disabled:opacity-50 disabled:hover:brightness-100 ${look[variant]} ${scale[size]} ${className}`}
      {...rest}
    />
  )
}
