<script setup lang="ts">
import { ref, watch, nextTick, onBeforeUnmount } from 'vue'
import { useEditor, EditorContent } from '@tiptap/vue-3'
import StarterKit from '@tiptap/starter-kit'
import Placeholder from '@tiptap/extension-placeholder'
import Image from '@tiptap/extension-image'

const props = defineProps<{
  modelValue: string
  placeholder?: string
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
}>()

const editor = useEditor({
  content: props.modelValue || '',
  extensions: [
    StarterKit.configure({
      // 邮件场景用不上的块级元素，关掉避免误触发奇怪结构
      heading: false,
      codeBlock: false,
      horizontalRule: false,
      link: {
        openOnClick: false,
        autolink: true,
        HTMLAttributes: { rel: 'noopener noreferrer nofollow', target: '_blank' },
      },
    }),
    Placeholder.configure({ placeholder: props.placeholder ?? '' }),
    Image.configure({ inline: false, HTMLAttributes: { class: 'rte-img' } }),
  ],
  editorProps: {
    attributes: { class: 'rte-content' },
  },
  onUpdate: () => {
    emit('update:modelValue', editor.value?.getHTML() ?? '')
  },
})

// 外部（草稿恢复 / prefill / reset）改 modelValue 时同步进编辑器，避免回环
watch(
  () => props.modelValue,
  (val) => {
    const inst = editor.value
    if (!inst) return
    if ((val || '') !== inst.getHTML()) {
      inst.commands.setContent(val || '', { emitUpdate: false })
    }
  },
)

onBeforeUnmount(() => editor.value?.destroy())

// 应用内自定义弹窗（替代原生 window.prompt），链接 + 图片共用
const urlDialog = ref<{ open: boolean; mode: 'link' | 'image'; value: string }>({
  open: false,
  mode: 'link',
  value: '',
})
const urlInput = ref<HTMLInputElement | null>(null)

function openLinkDialog() {
  const prev = editor.value?.getAttributes('link').href as string | undefined
  urlDialog.value = { open: true, mode: 'link', value: prev ?? '' }
  nextTick(() => urlInput.value?.focus())
}

function openImageDialog() {
  urlDialog.value = { open: true, mode: 'image', value: '' }
  nextTick(() => urlInput.value?.focus())
}

function cancelUrlDialog() {
  urlDialog.value.open = false
  editor.value?.chain().focus().run()
}

function confirmUrlDialog() {
  const { mode, value } = urlDialog.value
  const url = value.trim()
  urlDialog.value.open = false
  const inst = editor.value
  if (!inst) return
  if (mode === 'link') {
    if (!url) {
      inst.chain().focus().extendMarkRange('link').unsetLink().run()
    } else {
      inst.chain().focus().extendMarkRange('link').setLink({ href: url }).run()
    }
  } else if (url) {
    inst.chain().focus().setImage({ src: url }).run()
  }
}

function isActive(name: string, attrs?: Record<string, unknown>): boolean {
  return editor.value?.isActive(name, attrs) ?? false
}

// 暴露给父组件：纯文本兜底 + 是否为空
defineExpose({
  getText: () => editor.value?.getText() ?? '',
  isEmpty: () => editor.value?.isEmpty ?? true,
})
</script>

<template>
  <div class="rte">
    <div v-if="editor" class="rte-toolbar">
      <button
        type="button" class="rte-btn" :class="{ on: isActive('bold') }"
        title="加粗 (Ctrl+B)" @click="editor.chain().focus().toggleBold().run()"
      ><b>B</b></button>
      <button
        type="button" class="rte-btn" :class="{ on: isActive('italic') }"
        title="斜体 (Ctrl+I)" @click="editor.chain().focus().toggleItalic().run()"
      ><i>I</i></button>
      <button
        type="button" class="rte-btn" :class="{ on: isActive('underline') }"
        title="下划线 (Ctrl+U)" @click="editor.chain().focus().toggleUnderline().run()"
      ><u>U</u></button>
      <button
        type="button" class="rte-btn" :class="{ on: isActive('strike') }"
        title="删除线" @click="editor.chain().focus().toggleStrike().run()"
      ><s>S</s></button>

      <span class="rte-sep" />

      <button
        type="button" class="rte-btn" :class="{ on: isActive('bulletList') }"
        title="无序列表" @click="editor.chain().focus().toggleBulletList().run()"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <line x1="9" y1="6" x2="20" y2="6" /><line x1="9" y1="12" x2="20" y2="12" /><line x1="9" y1="18" x2="20" y2="18" />
          <circle cx="4" cy="6" r="1" fill="currentColor" /><circle cx="4" cy="12" r="1" fill="currentColor" /><circle cx="4" cy="18" r="1" fill="currentColor" />
        </svg>
      </button>
      <button
        type="button" class="rte-btn" :class="{ on: isActive('orderedList') }"
        title="有序列表" @click="editor.chain().focus().toggleOrderedList().run()"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <line x1="10" y1="6" x2="21" y2="6" /><line x1="10" y1="12" x2="21" y2="12" /><line x1="10" y1="18" x2="21" y2="18" />
          <path d="M4 6h1v4M4 10h2M6 18H4l2-2.5V14H4" stroke-width="1.5" />
        </svg>
      </button>
      <button
        type="button" class="rte-btn" :class="{ on: isActive('blockquote') }"
        title="引用" @click="editor.chain().focus().toggleBlockquote().run()"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <path d="M3 21c3 0 7-1 7-8V5H3v8h4M14 21c3 0 7-1 7-8V5h-7v8h4" />
        </svg>
      </button>
      <button
        type="button" class="rte-btn" :class="{ on: isActive('link') }"
        title="链接" @click="openLinkDialog"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" />
          <path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" />
        </svg>
      </button>

      <button
        type="button" class="rte-btn"
        title="插入图片" @click="openImageDialog"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <rect x="3" y="3" width="18" height="18" rx="2" /><circle cx="8.5" cy="8.5" r="1.5" /><path d="M21 15l-5-5L5 21" />
        </svg>
      </button>

      <span class="rte-sep" />

      <button
        type="button" class="rte-btn"
        title="清除格式" @click="editor.chain().focus().unsetAllMarks().clearNodes().run()"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <path d="M4 7V4h16v3M9 20h6M12 4v16" /><line x1="4" y1="20" x2="20" y2="4" stroke-width="1.5" />
        </svg>
      </button>
    </div>

    <EditorContent :editor="editor" class="rte-editor" />

    <Teleport to="body">
      <div v-if="urlDialog.open" class="rte-dialog-mask" @click.self="cancelUrlDialog">
        <div class="rte-dialog">
          <div class="rte-dialog-title">{{ urlDialog.mode === 'link' ? '插入链接' : '插入图片' }}</div>
          <input
            ref="urlInput"
            v-model="urlDialog.value"
            class="rte-dialog-input"
            :placeholder="urlDialog.mode === 'link' ? 'https://（留空移除链接）' : '图片地址 https://…'"
            @keydown.enter.prevent="confirmUrlDialog"
            @keydown.esc.prevent="cancelUrlDialog"
          />
          <div class="rte-dialog-actions">
            <button type="button" class="rte-dialog-btn ghost" @click="cancelUrlDialog">取消</button>
            <button type="button" class="rte-dialog-btn primary" @click="confirmUrlDialog">确定</button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.rte {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}

.rte-toolbar {
  display: flex;
  align-items: center;
  gap: 2px;
  padding: 6px 4px;
  border-bottom: 1px solid var(--c-border);
  flex-wrap: wrap;
  flex-shrink: 0;
}
.rte-btn {
  min-width: 28px;
  height: 28px;
  padding: 0 6px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--c-t2);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  font-family: var(--font);
  transition: background 0.08s, color 0.08s;
}
.rte-btn:hover { background: var(--c-hover); color: var(--c-t0); }
.rte-btn.on { background: var(--c-primary-soft); color: var(--c-primary-text); }
.rte-btn svg { width: 15px; height: 15px; }
.rte-btn b, .rte-btn i, .rte-btn u, .rte-btn s { font-size: 13px; line-height: 1; }
.rte-sep {
  width: 1px;
  height: 16px;
  background: var(--c-border);
  margin: 0 4px;
}

.rte-editor {
  flex: 1;
  overflow-y: auto;
  min-height: 0;
}

/* 自定义 URL 弹窗 */
.rte-dialog-mask {
  position: fixed;
  inset: 0;
  z-index: 320;
  background: rgba(0, 0, 0, 0.28);
  backdrop-filter: blur(2px);
  display: flex;
  align-items: center;
  justify-content: center;
  animation: rteFade 0.12s var(--ease);
}
@keyframes rteFade { from { opacity: 0; } }
.rte-dialog {
  width: 380px;
  max-width: 90vw;
  background: var(--c-bg2);
  border: 1px solid var(--c-border2);
  border-radius: 12px;
  box-shadow: var(--c-float-shadow);
  padding: 18px;
}
.rte-dialog-title {
  font-size: 13.5px;
  font-weight: 580;
  color: var(--c-t0);
  margin-bottom: 12px;
}
.rte-dialog-input {
  width: 100%;
  height: 36px;
  padding: 0 12px;
  border: 1px solid var(--c-border);
  border-radius: 8px;
  background: var(--c-bg);
  color: var(--c-t0);
  font-size: 13px;
  font-family: var(--font);
  outline: none;
  transition: border-color 0.12s;
  box-sizing: border-box;
}
.rte-dialog-input:focus { border-color: var(--c-primary); }
.rte-dialog-input::placeholder { color: var(--c-t4); }
.rte-dialog-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 14px;
}
.rte-dialog-btn {
  height: 30px;
  padding: 0 16px;
  border-radius: 7px;
  font-size: 12.5px;
  font-weight: 520;
  font-family: var(--font);
  cursor: pointer;
  border: 1px solid transparent;
  transition: filter 0.12s, color 0.12s, border-color 0.12s;
}
.rte-dialog-btn.ghost {
  background: transparent;
  border-color: var(--c-border);
  color: var(--c-t2);
}
.rte-dialog-btn.ghost:hover { color: var(--c-t0); border-color: var(--c-border2); }
.rte-dialog-btn.primary { background: var(--c-gradient2); color: #fff; }
.rte-dialog-btn.primary:hover { filter: brightness(1.08); }
</style>

<style>
/* tiptap 内容区样式（非 scoped，作用于 .rte-content prosemirror 区域） */
.rte-content {
  outline: none;
  min-height: 160px;
  padding: 12px 2px;
  color: var(--c-t1);
  font-size: 14px;
  line-height: 1.7;
  font-family: var(--font);
}
.rte-content p { margin: 0 0 0.6em; }
.rte-content p:last-child { margin-bottom: 0; }
/* tailwind preflight 会清掉 list marker，这里显式恢复 */
.rte-content ul {
  list-style: disc outside;
  padding-left: 1.5em;
  margin: 0 0 0.6em;
}
.rte-content ol {
  list-style: decimal outside;
  padding-left: 1.5em;
  margin: 0 0 0.6em;
}
.rte-content li { margin: 0.15em 0; }
.rte-content li p { margin: 0; }
.rte-content blockquote {
  border-left: 3px solid var(--c-primary);
  padding: 2px 0 2px 14px;
  margin: 0 0 0.6em;
  color: var(--c-t2);
}
.rte-content img { max-width: 100%; height: auto; border-radius: 6px; }
.rte-content a { color: var(--c-primary-text); text-decoration: underline; }
.rte-content:focus { outline: none; }
/* 空状态 placeholder（首段为空时显示） */
.rte-content p.is-editor-empty:first-child::before {
  content: attr(data-placeholder);
  color: var(--c-t4);
  float: left;
  height: 0;
  pointer-events: none;
}
</style>
