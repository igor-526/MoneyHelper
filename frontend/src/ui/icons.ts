import {
  Activity,
  ArrowDownWideNarrow,
  ArrowUpNarrowWide,
  Banknote,
  Bitcoin,
  Briefcase,
  Bus,
  CalendarClock,
  CalendarDays,
  Car,
  CircleHelp,
  Coins,
  CreditCard,
  CupSoda,
  Download,
  Ellipsis,
  ExternalLink,
  FileText,
  Film,
  FolderInput,
  Funnel,
  Gamepad2,
  Gift,
  GraduationCap,
  HeartPulse,
  House,
  Landmark,
  Laptop,
  ListChecks,
  LogOut,
  type LucideIcon,
  MapPin,
  Moon,
  Paperclip,
  PartyPopper,
  Pencil,
  PiggyBank,
  Plane,
  Plus,
  Settings,
  Share,
  Shirt,
  ShoppingBag,
  ShoppingCart,
  Smartphone,
  Sparkles,
  Sun,
  Tag,
  Trash2,
  TrendingDown,
  TrendingUp,
  Upload,
  Utensils,
  Wallet,
  WifiOff,
  Wine,
  X,
  Zap,
} from "lucide-react";

/**
 * Бизнес-иконки категорий и кошельков — синхронизированы с backend/src/seeds/icons.json
 * (проверяется тестом icons.sync.test.ts). Изменение состава требует правки обоих файлов.
 */
const BUSINESS_ICONS: Record<string, LucideIcon> = {
  activity: Activity,
  banknote: Banknote,
  bitcoin: Bitcoin,
  briefcase: Briefcase,
  bus: Bus,
  "calendar-clock": CalendarClock,
  "calendar-days": CalendarDays,
  car: Car,
  coins: Coins,
  "credit-card": CreditCard,
  "cup-soda": CupSoda,
  ellipsis: Ellipsis,
  film: Film,
  "gamepad-2": Gamepad2,
  gift: Gift,
  "graduation-cap": GraduationCap,
  "heart-pulse": HeartPulse,
  house: House,
  landmark: Landmark,
  laptop: Laptop,
  "map-pin": MapPin,
  "party-popper": PartyPopper,
  "piggy-bank": PiggyBank,
  plane: Plane,
  shirt: Shirt,
  "shopping-bag": ShoppingBag,
  "shopping-cart": ShoppingCart,
  smartphone: Smartphone,
  sparkles: Sparkles,
  "trending-down": TrendingDown,
  "trending-up": TrendingUp,
  utensils: Utensils,
  wallet: Wallet,
  wine: Wine,
  zap: Zap,
};

/** Иконки интерфейса приложения — не относятся к категориям/кошелькам, вне реестра iconpack. */
const UI_ICONS: Record<string, LucideIcon> = {
  settings: Settings,
  sun: Sun,
  moon: Moon,
  "log-out": LogOut,
  download: Download,
  funnel: Funnel,
  pencil: Pencil,
  "trash-2": Trash2,
  tag: Tag,
  share: Share,
  "wifi-off": WifiOff,
  "folder-input": FolderInput,
  "list-checks": ListChecks,
  plus: Plus,
  x: X,
  paperclip: Paperclip,
  "file-text": FileText,
  "external-link": ExternalLink,
  upload: Upload,
  "arrow-down-wide-narrow": ArrowDownWideNarrow,
  "arrow-up-narrow-wide": ArrowUpNarrowWide,
};

/**
 * Закрытый набор иконок Lucide по именам (kebab-case), как они хранятся в БД.
 * Статическая карта (а не динамическая подгрузка) нужна, чтобы бандл и precache PWA не раздувались.
 */
export const ICONS: Record<string, LucideIcon> = { ...BUSINESS_ICONS, ...UI_ICONS };

/** Имена бизнес-иконок — для сверки с backend/src/seeds/icons.json (см. icons.sync.test.ts). */
export const BUSINESS_ICON_NAMES: readonly string[] = Object.keys(BUSINESS_ICONS);

export const FALLBACK_ICON: LucideIcon = CircleHelp;

export function resolveIcon(name: string): LucideIcon {
  return ICONS[name.trim().toLowerCase()] ?? FALLBACK_ICON;
}
