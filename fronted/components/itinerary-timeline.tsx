"use client"

import { AnimatePresence, motion } from "framer-motion"
import {
  Bike,
  Bus,
  Car,
  Clock,
  Footprints,
  MapPin,
  Navigation,
  RefreshCw,
} from "lucide-react"

import { Button } from "@/components/ui/button"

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

interface ItineraryTimelineProps {
  days: DayData[]
  onDismissCard: (dayIndex: number, cardIndex: number) => void
}

export function ItineraryTimeline({
  days,
  onDismissCard,
}: ItineraryTimelineProps) {
  return (
    <div className="relative">
      <div className="mb-8 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="h-2 w-2 rounded-full bg-primary" />
          <span className="text-lg font-semibold text-foreground">
            为你生成的行程
          </span>
        </div>
        <div className="flex items-center gap-2 rounded-full bg-muted px-4 py-2 text-sm text-muted-foreground">
          <RefreshCw className="h-4 w-4" />
          <span>点击“换一个”重新生成候选方案</span>
        </div>
      </div>

      <div className="space-y-10">
        {days.map((day, dayIndex) => (
          <div key={day.day} className="relative">
            <div className="mb-6 flex items-center gap-4">
              <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-primary/10">
                <span className="text-lg font-bold text-primary">D{day.day}</span>
              </div>
              <div>
                <span className="text-lg font-semibold text-foreground">
                  第 {day.day} 天
                </span>
                <span className="ml-2 text-base text-muted-foreground">
                  ({day.label})
                </span>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2 xl:grid-cols-3">
              {day.cards.map((card, cardIndex) => (
                <TimelineCard
                  key={card.id}
                  card={card}
                  onDismiss={() => onDismissCard(dayIndex, cardIndex)}
                  isLast={cardIndex === day.cards.length - 1}
                />
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

interface TimelineCardProps {
  card: POICard
  onDismiss: () => void
  isLast: boolean
}

const transitModeConfig = {
  walk: { icon: Footprints, label: "步行", color: "text-emerald-600" },
  bike: { icon: Bike, label: "骑行", color: "text-sky-600" },
  drive: { icon: Car, label: "打车", color: "text-blue-600" },
  transit: { icon: Bus, label: "公交/地铁", color: "text-orange-600" },
}

function TransportBadge({
  mode,
  label,
}: {
  mode: POICard["transportModeCode"]
  label: string
}) {
  const config = transitModeConfig[mode]
  const Icon = config.icon

  return (
    <div className="mt-3 inline-flex items-center gap-2 rounded-full bg-muted px-3 py-1.5 text-xs font-medium text-foreground">
      <Icon className={`h-3.5 w-3.5 ${config.color}`} />
      <span>本段交通：{label}</span>
    </div>
  )
}

function TransitConnector({ transit }: { transit: TransitInfo }) {
  const config = transitModeConfig[transit.mode]
  const Icon = config.icon

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: 0.2 }}
      className="mt-4 flex items-center justify-center"
    >
      <div className="flex items-center gap-3 rounded-full border border-dashed border-border bg-muted/30 px-4 py-2 backdrop-blur-sm">
        <div className={`flex items-center gap-1.5 ${config.color}`}>
          <Icon className="h-4 w-4" />
          <span className="text-xs font-medium">{config.label}</span>
        </div>
        <div className="h-3 w-px bg-border" />
        <span className="text-xs text-muted-foreground">{transit.duration}</span>
        <div className="h-3 w-px bg-border" />
        <span className="text-xs text-muted-foreground">{transit.distance}</span>
        <div className="flex items-center gap-1 text-muted-foreground/50">
          <span className="text-[10px]">至下一站</span>
          <svg
            className="h-3 w-3"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
          >
            <path d="M5 12h14M12 5l7 7-7 7" />
          </svg>
        </div>
      </div>
    </motion.div>
  )
}

function TimelineCard({ card, onDismiss, isLast }: TimelineCardProps) {
  if (card.isRegenerating) {
    return (
      <motion.div
        initial={{ opacity: 0, scale: 0.95 }}
        animate={{ opacity: 1, scale: 1 }}
        className="flex h-[320px] items-center justify-center rounded-2xl border border-dashed border-border bg-muted/50"
      >
        <div className="flex flex-col items-center gap-3">
          <RefreshCw className="h-8 w-8 animate-spin text-primary" />
          <span className="text-sm text-muted-foreground">正在重新生成...</span>
        </div>
      </motion.div>
    )
  }

  return (
    <AnimatePresence mode="wait">
      <motion.div
        key={card.id}
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: -20 }}
        transition={{ type: "spring", stiffness: 300, damping: 30 }}
        className="group relative overflow-hidden rounded-2xl border border-border bg-card shadow-sm transition-shadow hover:shadow-lg"
      >
        <div className="absolute left-3 top-3 z-10">
          <span className="rounded-full bg-foreground/80 px-3 py-1 text-sm font-semibold text-background backdrop-blur-sm">
            {card.time}
          </span>
        </div>

        <div className="relative h-40 overflow-hidden bg-muted">
          <img
            src={card.imageUrl}
            alt={card.poiName}
            className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-105"
          />
          <div className="absolute bottom-3 left-3">
            <span className="rounded-full bg-background/90 px-3 py-1 text-sm font-medium text-foreground backdrop-blur-sm">
              {card.category}
            </span>
          </div>
          {card.costPerPerson > 0 ? (
            <div className="absolute bottom-3 right-3">
              <span className="rounded-full bg-primary px-3 py-1 text-sm font-semibold text-primary-foreground">
                ￥{card.costPerPerson}/人
              </span>
            </div>
          ) : (
            <div className="absolute bottom-3 right-3">
              <span className="rounded-full bg-emerald-500 px-3 py-1 text-sm font-semibold text-white">
                免费
              </span>
            </div>
          )}
        </div>

        <div className="p-4">
          <h3 className="text-base font-semibold text-foreground">{card.title}</h3>
          <p className="mt-2 text-sm text-muted-foreground line-clamp-2">
            {card.description}
          </p>

          <div className="mt-3 flex items-center gap-2">
            <MapPin className="h-4 w-4 text-primary" />
            <span className="text-sm font-medium text-foreground">
              {card.poiName}
            </span>
          </div>

          <TransportBadge
            mode={card.transportModeCode}
            label={card.transportModeLabel}
          />

          <div className="mt-2 flex items-center gap-2">
            <Clock className="h-4 w-4 text-muted-foreground" />
            <span className="text-sm text-muted-foreground">{card.openHours}</span>
          </div>

          <div className="mt-4 flex gap-3">
            <Button variant="outline" size="sm" className="h-10 flex-1 rounded-xl">
              <Navigation className="mr-2 h-4 w-4" />
              导航
            </Button>
            <Button
              variant="ghost"
              size="sm"
              className="h-10 flex-1 rounded-xl"
              onClick={onDismiss}
            >
              <RefreshCw className="mr-2 h-4 w-4" />
              换一个
            </Button>
          </div>

          {!isLast && card.transitToNext && (
            <TransitConnector transit={card.transitToNext} />
          )}
        </div>
      </motion.div>
    </AnimatePresence>
  )
}
