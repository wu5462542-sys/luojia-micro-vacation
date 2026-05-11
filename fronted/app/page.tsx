"use client"

import { useState } from "react"

import { ChatHeader, type PreferenceTag } from "@/components/chat-header"
import { ItineraryTimeline } from "@/components/itinerary-timeline"
import { TripSummary } from "@/components/trip-summary"
import { Skeleton } from "@/components/ui/skeleton"

interface TransitInfo {
  mode: "walk" | "bike" | "drive" | "transit"
  duration: string
  distance: string
}

interface POICard {
  id: string
  time: string
  title: string
  description: string
  poiName: string
  imageUrl: string
  openHours: string
  costPerPerson: number
  category: string
  transportModeLabel: string
  transportModeCode: "walk" | "bike" | "drive" | "transit"
  isRegenerating: boolean
  transitToNext?: TransitInfo
}

interface DayData {
  day: number
  label: string
  cards: POICard[]
}

interface ApiCard {
  time?: string
  title?: string
  description?: string
  poiName?: string
  costPerPerson?: string | number
  category?: string
  transportMode?: string
  transportModeCode?: string
  transitToNext?: string
  transitToNextCode?: string | null
}

interface PlanApiResponse {
  success?: boolean
  message?: string
  cards?: ApiCard[]
  preferences?: string[]
}

interface GeneratePayload {
  query: string
  preferences: PreferenceTag[]
}

interface PlanRequestPayload {
  query: string
  preferences: string[]
  excluded_poi_names?: string[]
  regenerate_index?: number
}

const PLACEHOLDER_IMAGE = "/placeholder.svg?height=120&width=200"

export default function VacationPlanner() {
  const [showItinerary, setShowItinerary] = useState(false)
  const [isLoading, setIsLoading] = useState(false)
  const [itineraryData, setItineraryData] = useState<DayData[]>([])
  const [statusMessage, setStatusMessage] = useState(
    "在左侧输入需求，AI 会生成一条周末微度假路线。",
  )
  const [lastRequest, setLastRequest] = useState<GeneratePayload | null>(null)

  const requestPlan = async (
    payload: PlanRequestPayload,
  ): Promise<PlanApiResponse> => {
    const res = await fetch("http://127.0.0.1:8000/api/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })

    const data: PlanApiResponse = await res.json()
    if (!res.ok) {
      throw new Error(data.message || "后端服务返回异常。")
    }

    return data
  }

  const markCardRegenerating = (
    dayIndex: number,
    cardIndex: number,
    isRegenerating: boolean,
  ) => {
    setItineraryData((prev: DayData[]) =>
      prev.map((day: DayData, currentDayIndex: number) => {
        if (currentDayIndex !== dayIndex) {
          return day
        }

        return {
          ...day,
          cards: day.cards.map((card: POICard, currentCardIndex: number) =>
            currentCardIndex === cardIndex
              ? { ...card, isRegenerating }
              : card,
          ),
        }
      }),
    )
  }

  const handleDismissCard = async (dayIndex: number, cardIndex: number) => {
    if (!lastRequest) {
      setStatusMessage("请先生成一次路线，再使用“换一个”。")
      return
    }

    const currentCard = itineraryData[dayIndex]?.cards[cardIndex]
    if (!currentCard) {
      return
    }

    markCardRegenerating(dayIndex, cardIndex, true)
    setStatusMessage(`正在替换 ${currentCard.poiName} ...`)

    try {
      const data = await requestPlan({
        query: lastRequest.query,
        preferences: lastRequest.preferences.map((item) => item.label),
        excluded_poi_names: [currentCard.poiName, currentCard.title],
        regenerate_index: cardIndex,
      })

      const mappedDays = buildDayData(data.cards ?? [])
      setItineraryData(mappedDays)
      setShowItinerary(mappedDays.length > 0)
      setStatusMessage(data.message || "已为你换了一个新方案。")
    } catch (error) {
      console.error("Failed to regenerate itinerary card:", error)
      markCardRegenerating(dayIndex, cardIndex, false)
      setStatusMessage(
        error instanceof Error ? error.message : "换一个失败，请稍后再试。",
      )
    }
  }

  const handleGenerate = async ({ query, preferences }: GeneratePayload) => {
    setLastRequest({ query, preferences })
    setIsLoading(true)
    setShowItinerary(false)

    const preferenceLabels = preferences.map((item) => item.label)
    const preferenceText = preferenceLabels.length
      ? `当前偏好：${preferenceLabels.join("、")}`
      : "未选择额外偏好"
    setStatusMessage(`正在连接规划服务... ${preferenceText}`)

    try {
      const data = await requestPlan({
        query,
        preferences: preferenceLabels,
      })

      const mappedDays = buildDayData(data.cards ?? [])
      setItineraryData(mappedDays)
      setShowItinerary(mappedDays.length > 0)
      setStatusMessage(
        mappedDays.length > 0
          ? data.message || "规划完成。"
          : "这次没有生成路线，换个更具体的描述再试试。",
      )
    } catch (error) {
      console.error("Failed to generate itinerary:", error)
      setItineraryData([])
      setShowItinerary(false)
      setStatusMessage(
        error instanceof Error
          ? error.message
          : "请求失败，请确认后端服务已经启动。",
      )
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-background">
      <div className="mx-auto max-w-7xl">
        <div className="flex min-h-screen">
          <aside className="sticky top-0 h-screen w-full max-w-sm shrink-0 border-r border-border bg-card lg:max-w-md">
            <ChatHeader onGenerate={handleGenerate} isLoading={isLoading} />

            {showItinerary && itineraryData.length > 0 && (
              <div className="px-6 pb-6">
                <TripSummary
                  totalCost={calculateTotalCost(itineraryData)}
                  totalTime={estimateTotalTime(itineraryData)}
                  totalDistance="以路线结果为准"
                />
              </div>
            )}
          </aside>

          <main className="flex-1 overflow-auto">
            {isLoading && (
              <div className="p-8">
                <LoadingState />
              </div>
            )}

            {!isLoading && showItinerary && itineraryData.length > 0 && (
              <div className="p-8">
                <ItineraryTimeline
                  days={itineraryData}
                  onDismissCard={handleDismissCard}
                />
              </div>
            )}

            {!isLoading && !showItinerary && (
              <div className="flex h-full items-center justify-center p-8">
                <div className="max-w-md text-center">
                  <div className="mb-4 text-6xl">🗺️</div>
                  <h2 className="text-xl font-semibold text-foreground">
                    开始规划你的周末
                  </h2>
                  <p className="mt-2 text-muted-foreground">{statusMessage}</p>
                </div>
              </div>
            )}
          </main>
        </div>
      </div>
    </div>
  )
}

function LoadingState() {
  return (
    <div className="space-y-8">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-lg font-semibold text-foreground">
            AI 正在规划路线
          </p>
          <p className="mt-2 text-sm text-muted-foreground">
            正在调用后端服务，请稍候...
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2 xl:grid-cols-3">
        {Array.from({ length: 3 }).map((_, index) => (
          <div
            key={index}
            className="overflow-hidden rounded-2xl border border-border bg-card p-4 shadow-sm"
          >
            <Skeleton className="h-40 w-full rounded-xl" />
            <Skeleton className="mt-4 h-5 w-20 rounded-full" />
            <Skeleton className="mt-4 h-6 w-2/3" />
            <Skeleton className="mt-3 h-4 w-full" />
            <Skeleton className="mt-2 h-4 w-5/6" />
            <Skeleton className="mt-4 h-4 w-1/2" />
            <div className="mt-5 flex gap-3">
              <Skeleton className="h-10 flex-1 rounded-xl" />
              <Skeleton className="h-10 flex-1 rounded-xl" />
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

function buildDayData(cards: ApiCard[]): DayData[] {
  if (!cards.length) {
    return []
  }

  return [
    {
      day: 1,
      label: "AI 规划",
      cards: cards.map((card, index) => ({
        id: `plan-${index + 1}`,
        time: card.time || `第 ${index + 1} 站`,
        title: card.title || card.poiName || "待定地点",
        description: card.description || "已生成路线建议。",
        poiName: card.poiName || card.title || "待定地点",
        imageUrl: PLACEHOLDER_IMAGE,
        openHours: "请以商家实际营业时间为准",
        costPerPerson: parseCost(card.costPerPerson),
        category: card.category || "周末微游",
        transportModeLabel: card.transportMode || "待确认",
        transportModeCode: mapTransitMode(card.transportModeCode),
        isRegenerating: false,
        transitToNext: buildTransitInfo(card, index, cards.length),
      })),
    },
  ]
}

function buildTransitInfo(
  card: ApiCard,
  index: number,
  totalCards: number,
): TransitInfo | undefined {
  if (index === totalCards - 1) {
    return undefined
  }

  return {
    mode: mapTransitMode(card.transitToNextCode || card.transportModeCode),
    duration: card.transitToNext || "查看下一段路线",
    distance: "以地图规划结果为准",
  }
}

function mapTransitMode(value?: string | null): TransitInfo["mode"] {
  const normalized = (value || "").toLowerCase()

  if (normalized.includes("walk") || normalized.includes("步行")) {
    return "walk"
  }
  if (normalized.includes("bike") || normalized.includes("骑行")) {
    return "bike"
  }
  if (
    normalized.includes("taxi") ||
    normalized.includes("drive") ||
    normalized.includes("car") ||
    normalized.includes("打车") ||
    normalized.includes("驾车")
  ) {
    return "drive"
  }

  return "transit"
}

function parseCost(value?: string | number): number {
  if (typeof value === "number") {
    return value
  }

  if (!value) {
    return 0
  }

  if (value.includes("免费") || value.toLowerCase().includes("free")) {
    return 0
  }

  const matched = value.match(/\d+/)
  return matched ? Number(matched[0]) : 0
}

function calculateTotalCost(data: DayData[]) {
  return data.reduce(
    (sum, day) =>
      sum + day.cards.reduce((daySum, card) => daySum + card.costPerPerson, 0),
    0,
  )
}

function estimateTotalTime(data: DayData[]) {
  const totalStops = data.reduce((sum, day) => sum + day.cards.length, 0)
  const estimatedHours = Math.max(2, totalStops * 1.5)
  return `约 ${estimatedHours} 小时`
}
