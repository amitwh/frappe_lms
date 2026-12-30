// What this build is, stamped into the app and written beside it, so a screen
// left running an older build can tell that the server has moved on.
import { execFileSync } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'

const git = (args, cwd) => {
	try {
		return execFileSync('git', args, {
			cwd,
			stdio: ['ignore', 'pipe', 'ignore'],
		})
			.toString()
			.trim()
	} catch {
		return ''
	}
}

export function buildInfo(root = import.meta.dirname, now = new Date()) {
	const init = fs.readFileSync(
		path.resolve(root, '../lms/__init__.py'),
		'utf8'
	)
	return {
		version:
			/__version__\s*=\s*["']([^"']+)["']/.exec(init)?.[1] ?? 'unknown',
		// An image build without the git history still has the revision it was given.
		commit:
			git(['rev-parse', '--short', 'HEAD'], root) ||
			process.env.LMS_APP_REV ||
			'unknown',
		built_at: now.toISOString(),
	}
}

/** Writes build.json next to the built app, where the server reads it. */
export function writeBuildInfo(info, outDir) {
	return {
		name: 'lms-build-info',
		apply: 'build',
		closeBundle() {
			fs.mkdirSync(outDir, { recursive: true })
			fs.writeFileSync(
				path.join(outDir, 'build.json'),
				JSON.stringify(info)
			)
		},
	}
}
