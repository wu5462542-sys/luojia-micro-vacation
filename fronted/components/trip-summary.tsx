import { Wallet, Clock, MapPin } from "lucide-react"

interface TripSummaryProps {
  totalCost: number
  totalTime: string
  totalDistance: string
}

export function TripSummary({ totalCost, totalTime, totalDistance }: TripSummaryProps) {
  return (
    <div className="rounded-2xl border border-border bg-background p-5 shadow-sm">
      <h3 className="mb-4 text-base font-semibold text-foreground">行程总览</h3>
      
      <div className="space-y-3">
        <div className="flex items-center justify-between rounded-xl bg-muted/50 p-4">
          <div className="flex items-center gap-3">
            <Wallet className="h-5 w-5 text-primary" />
            <span className="text-sm text-muted-foreground">预计花费</span>
          </div>
          <span className="text-lg font-bold text-foreground">¥{totalCost}</span>
        </div>
        
        <div className="flex items-center justify-between rounded-xl bg-muted/50 p-4">
          <div className="flex items-center gap-3">
            <Clock className="h-5 w-5 text-primary" />
            <span className="text-sm text-muted-foreground">游玩时长</span>
          </div>
          <span className="text-lg font-bold text-foreground">{totalTime.replace("约 ", "")}</span>
        </div>
        
        <div className="flex items-center justify-between rounded-xl bg-muted/50 p-4">
          <div className="flex items-center gap-3">
            <MapPin className="h-5 w-5 text-primary" />
            <span className="text-sm text-muted-foreground">行程距离</span>
          </div>
          <span className="text-lg font-bold text-foreground">{totalDistance.replace("约 ", "")}</span>
        </div>
      </div>

      <p className="mt-4 text-center text-sm text-muted-foreground">
        基于武大研究生偏好生成 · 安静 · 预算友好
      </p>
    </div>
  )
}
