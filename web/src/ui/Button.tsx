import type { ButtonHTMLAttributes } from 'react'

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'
type Size = 'sm' | 'md'

const look: Record<Variant, string> = {
  primary: 'bg-accent text-white border border-transparent hover:brightness-110',
  secondary: 'bg-surface-2 text-text border border-border-2 hover:border-leaf',
  ghost: 'bg-transparent text-text-2 border border-border hover:text-text hover:border-border-2',
  danger: 'bg-danger text-danger-text border border-[#5a2626] hover:brightness-125',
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
