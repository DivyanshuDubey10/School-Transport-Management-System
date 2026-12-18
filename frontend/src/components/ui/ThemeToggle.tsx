import { Moon, Sun } from 'lucide-react'
import { useTheme } from '../../context/ThemeContext'

interface ThemeToggleProps {
  variant?: 'icon' | 'pill'
  className?: string
}

export function ThemeToggle({ variant = 'icon', className = '' }: ThemeToggleProps) {
  const { isDark, toggleTheme } = useTheme()
  const label = isDark ? 'Switch to light mode' : 'Switch to dark mode'

  if (variant === 'pill') {
    return (
      <button
        type="button"
        onClick={toggleTheme}
        aria-label={label}
        title={label}
        className={[
          'inline-flex items-center gap-2 min-h-[40px] px-3 py-1.5 rounded-full border text-xs font-semibold transition-all active:scale-[0.97]',
          'bg-white/90 text-slate-700 border-slate-200 hover:bg-slate-100 shadow-sm',
          'dark:bg-slate-900/90 dark:text-slate-200 dark:border-slate-700 dark:hover:bg-slate-800',
          className,
        ].join(' ')}
      >
        <span className="relative flex h-4 w-4 items-center justify-center">
          <Sun
            size={15}
            className={[
              'absolute transition-all duration-300 text-amber-500',
              isDark ? 'rotate-90 scale-0 opacity-0' : 'rotate-0 scale-100 opacity-100',
            ].join(' ')}
          />
          <Moon
            size={15}
            className={[
              'absolute transition-all duration-300 text-sky-400',
              isDark ? 'rotate-0 scale-100 opacity-100' : '-rotate-90 scale-0 opacity-0',
            ].join(' ')}
          />
        </span>
        <span>{isDark ? 'Dark' : 'Light'}</span>
      </button>
    )
  }

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={label}
      title={label}
      className={[
        'relative min-h-[44px] min-w-[44px] lg:min-h-[34px] lg:min-w-[34px] flex items-center justify-center rounded-xl transition-all active:scale-[0.96]',
        'text-slate-500 hover:text-slate-800 hover:bg-slate-100 border border-transparent hover:border-slate-200/80',
        'dark:text-slate-400 dark:hover:text-amber-300 dark:hover:bg-slate-800 dark:hover:border-slate-700',
        className,
      ].join(' ')}
    >
      <Sun
        size={17}
        className={[
          'transition-all duration-300 text-amber-500',
          isDark ? 'rotate-90 scale-0 opacity-0 absolute' : 'rotate-0 scale-100 opacity-100',
        ].join(' ')}
      />
      <Moon
        size={17}
        className={[
          'transition-all duration-300 text-sky-400',
          isDark ? 'rotate-0 scale-100 opacity-100' : '-rotate-90 scale-0 opacity-0 absolute',
        ].join(' ')}
      />
    </button>
  )
}
