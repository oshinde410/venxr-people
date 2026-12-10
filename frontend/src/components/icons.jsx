import {
  Award, Crown, Flame, Handshake, Heart, Lightbulb, Medal, Rocket, Shield, Sparkles, Star, Target, ThumbsUp,
  Trophy, Users, Zap,
} from 'lucide-react'

export const BADGE_ICONS = {
  award: Award, star: Star, trophy: Trophy, rocket: Rocket, heart: Heart, lightbulb: Lightbulb, users: Users,
  target: Target, zap: Zap, shield: Shield, 'thumbs-up': ThumbsUp, sparkles: Sparkles, medal: Medal,
  flame: Flame, handshake: Handshake, crown: Crown,
}

export function BadgeIcon({ name, size = 22 }) {
  const Icon = BADGE_ICONS[name] || Award
  return <Icon size={size} strokeWidth={1.75} aria-hidden />
}
