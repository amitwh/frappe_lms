// Course and batch cards should read as one bordered surface rather than
// stacked bordered boxes. Each card keeps a single outer border/radius/background,
// clips its content, and uses the same subtle hover treatment.
import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { parse } from 'vue/compiler-sfc'

const SRC = join(__dirname, '..')

// @vue/compiler-core NodeTypes
const ELEMENT = 1
const TEXT = 2
const INTERPOLATION = 5
const ATTRIBUTE = 6
const DIRECTIVE = 7

type Prop = {
	type: number
	name: string
	value?: { content: string }
	arg?: { content: string }
	exp?: { content: string }
}

type Node = {
	type: number
	tag?: string
	content?: string
	props?: Prop[]
	children?: Node[]
}

const readSfc = (relativePath: string) =>
	readFileSync(join(SRC, relativePath), 'utf8')

const templateOf = (source: string) => {
	const ast = parse(source).descriptor.template?.ast as Node | undefined
	if (!ast) throw new Error('SFC has no template')
	return ast
}

const propClass = (p: Prop) => {
	if (p.type === ATTRIBUTE && p.name === 'class') return p.value?.content ?? ''
	const isClassBind =
		p.type === DIRECTIVE && p.name === 'bind' && p.arg?.content === 'class'
	return isClassBind ? p.exp?.content ?? '' : ''
}

const classTokens = (node: Node) =>
	(node.props ?? [])
		.map(propClass)
		.join(' ')
		.split(/\s+/)
		.filter(Boolean)

const walkElements = (ast: Node, visit: (node: Node) => void) => {
	const walk = (node: Node) => {
		if (node.type === ELEMENT) visit(node)
		if (node.type === TEXT || node.type === INTERPOLATION) return
		node.children?.forEach(walk)
	}
	ast.children?.forEach(walk)
}

const elements = (source: string) => {
	const nodes: Node[] = []
	walkElements(templateOf(source), (node) => nodes.push(node))
	return nodes
}

const rootClasses = (source: string) => {
	const root = templateOf(source).children?.find((n) => n.type === ELEMENT)
	if (!root) throw new Error('SFC template has no root element')
	return classTokens(root)
}

const allClasses = (source: string) =>
	elements(source).flatMap((node) => classTokens(node))

const elementClasses = (source: string, token: string) =>
	elements(source)
		.map(classTokens)
		.filter((tokens) => tokens.includes(token))

const hasAll = (classes: string[], expected: string[]) => {
	for (const cls of expected) expect(classes).toContain(cls)
}

const expectSingleSurface = (relativePath: string) => {
	const classes = rootClasses(readSfc(relativePath))
	hasAll(classes, [
		'bg-surface-elevation-1',
		'hover:border-outline-gray-3',
		'transition-colors',
		'border',
		'rounded-5',
	])
	return classes
}

const expectDescription = (relativePath: string) => {
	const descriptions = elementClasses(
		readSfc(relativePath),
		'short-introduction'
	)
	expect(descriptions).toHaveLength(1)
	hasAll(descriptions[0], ['text-p-sm', 'text-ink-gray-7'])
	expect(descriptions[0]).not.toContain('text-ink-gray-5')
}

describe('course card surface', () => {
	const source = readSfc('components/CourseCard.vue')

	it('uses one outer surface that clips its contents', () => {
		const classes = expectSingleSurface('components/CourseCard.vue')
		expect(classes).toContain('overflow-hidden')
		expect(classes).not.toContain('overflow-auto')
	})

	it('has no stale inner borders or radii', () => {
		const classes = allClasses(source)
		expect(classes).not.toContain('border-x-2')
		expect(classes).not.toContain('border-b-2')
		expect(classes).not.toContain('rounded-t-5')
		expect(classes).not.toContain('rounded-b-5')
		expect(classes.some((c) => c.startsWith('border-t'))).toBe(false)
		expect(classes.some((c) => c.startsWith('border-x'))).toBe(false)
	})

	it('renders the description with readable secondary colour', () => {
		expectDescription('components/CourseCard.vue')
	})
})

describe('batch card surface', () => {
	const source = readSfc('pages/Batches/components/BatchCard.vue')

	it('uses one outer surface with background and transition', () => {
		const classes = expectSingleSurface('pages/Batches/components/BatchCard.vue')
		expect(classes).toContain('p-4')
	})

	it('renders the description with readable secondary colour', () => {
		expectDescription('pages/Batches/components/BatchCard.vue')
	})

	it('has no stale inner borders or radii', () => {
		const classes = allClasses(source)
		expect(classes).not.toContain('border-x-2')
		expect(classes).not.toContain('border-b-2')
		expect(classes).not.toContain('border-2')
	})
})

describe('course card overlay surface', () => {
	const source = readSfc('components/CourseCardOverlay.vue')

	it('uses the same single surface treatment as the cards', () => {
		const classes = rootClasses(source)
		hasAll(classes, [
			'rounded-5',
			'border',
			'bg-surface-elevation-1',
			'min-w-80',
			'max-w-sm',
			'overflow-hidden',
		])
		expect(classes).not.toContain('border-2')
	})

	it('has no stale doubled border anywhere in the template', () => {
		expect(allClasses(source)).not.toContain('border-2')
	})
})
