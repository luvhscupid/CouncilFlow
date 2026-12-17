import { footer, REPO, RELEASES } from '../content'

export default function Footer() {
  return (
    <footer className="border-t border-ink/10 py-14">
      <div className="wrap flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between">
        <p className="m-0 max-w-md text-muted">{footer.identity}</p>
        <p className="m-0 flex gap-6">
          <a href={REPO} className="text-ink">{footer.github}</a>
          <a href={RELEASES} className="text-ink">{footer.releases}</a>
        </p>
      </div>
    </footer>
  )
}
