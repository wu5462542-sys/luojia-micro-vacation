"use client"

import { useState } from "react"
import { Send, Sparkles } from "lucide-react"

import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

export interface PreferenceTag {
  id: string
  label: string
}

interface ChatHeaderProps {
  onGenerate: (payload: { query: string; preferences: PreferenceTag[] }) => void
  isLoading?: boolean
}

const defaultTags: Array<PreferenceTag & { active: boolean }> = [
  { id: "budget_200", label: "预算 < 200", active: true },
  { id: "quiet", label: "安静", active: true },
  { id: "couple", label: "情侣", active: false },
  { id: "near_whu", label: "武大周边", active: true },
  { id: "food", label: "美食", active: false },
  { id: "culture", label: "文艺", active: false },
]

export function ChatHeader({
  onGenerate,
  isLoading = false,
}: ChatHeaderProps) {
  const [inputValue, setInputValue] = useState("")
  const [tags, setTags] = useState(defaultTags)

  const toggleTag = (id: string) => {
    setTags((prev) =>
      prev.map((tag) => (tag.id === id ? { ...tag, active: !tag.active } : tag)),
    )
  }

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const query = inputValue.trim()

    if (!query || isLoading) {
      return
    }

    const activePreferences = tags
      .filter((tag) => tag.active)
      .map(({ id, label }) => ({ id, label }))

    onGenerate({ query, preferences: activePreferences })
    setInputValue("")
  }

  return (
    <div className="border-b border-border bg-card">
      <div className="flex items-center justify-between px-6 py-5">
        <div className="flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-primary">
            <Sparkles className="h-6 w-6 text-primary-foreground" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-foreground">周末微度假</h1>
            <p className="text-sm text-muted-foreground">AI 行程规划师</p>
          </div>
        </div>
        <div className="flex h-9 items-center rounded-full bg-muted px-4">
          <span className="text-sm font-medium text-muted-foreground">
            武大研究生
          </span>
        </div>
      </div>

      <div className="px-6 pb-4">
        <form
          onSubmit={handleSubmit}
          className="flex items-center gap-3 rounded-2xl border border-border bg-background p-3 shadow-sm transition-shadow focus-within:shadow-md focus-within:ring-2 focus-within:ring-primary/20"
        >
          <input
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            placeholder="例如：去武大附近找个安静的咖啡馆"
            disabled={isLoading}
            className="flex-1 bg-transparent px-2 text-base text-foreground placeholder:text-muted-foreground focus:outline-none disabled:cursor-not-allowed disabled:opacity-60"
          />
          <Button
            type="submit"
            size="icon"
            className="h-10 w-10 rounded-xl"
            disabled={isLoading}
          >
            <Send className="h-4 w-4" />
          </Button>
        </form>
      </div>

      <div className="px-6 pb-5">
        <p className="mb-3 text-sm font-medium text-foreground">偏好筛选</p>
        <div className="flex flex-wrap gap-2">
          {tags.map((tag) => (
            <button
              key={tag.id}
              type="button"
              onClick={() => toggleTag(tag.id)}
              className={cn(
                "rounded-full px-4 py-2 text-sm font-medium transition-all",
                tag.active
                  ? "bg-primary text-primary-foreground shadow-sm"
                  : "bg-muted text-muted-foreground hover:bg-muted/80",
              )}
            >
              {tag.label}
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
