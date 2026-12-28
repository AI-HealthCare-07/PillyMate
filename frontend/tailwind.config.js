/** PillyMate design tokens — Figma "PillyMate color" 변수와 1:1로 맞춘 값 */
const t = (size, lh, ls) => [`${size}px`, { lineHeight: lh, letterSpacing: ls }];

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      // Warm Parenting Healthcare — 공통 디자인 토큰. 화면에서는 이 이름만 쓰고 색 값을 직접 쓰지 않아요.
      // 텍스트 조합은 WCAG AA(4.5:1) 확인. sage·plum·terra 기본값은 대비가 낮아 장식/배경에만 써요.
      colors: {
        stack: { first: '#EFE8DC', second: '#E6DED1', third: '#DDD4C5' }, // B1 스택 뒷면
        paper: '#F9F6F0',     // 전체 배경
        surface: '#FFFDF9',   // 콘텐츠 배경
        sunk: '#EFE5D5',      // 웜 베이지 — 눌린 칸, 세그먼트 바탕
        quiet: { DEFAULT: '#F2EFE9', hover: '#EAE5DC' }, // 연한 웜 그레이 — 창 안의 보조 버튼 바탕
        ink: '#302923',       // 기본 텍스트
        muted: '#6B6560',     // 보조 텍스트 (#77716B는 AA 미달이라 보정)
        faint: '#726C66',     // 옅은 텍스트 — paper/surface 위에서만
        line: '#E5DED3',      // 구분선
        edge: '#8C8279',      // 체크 원·체크박스 테두리 (비텍스트 3:1)
        brand: { DEFAULT: '#34482E', hover: '#2A3A25', active: '#22301E', soft: '#E3E7D3' }, // 딥 올리브 / 라이트 세이지
        'on-brand': '#FFFDF9',
        sage: '#8D9D66',      // 장식·진행 막대 등 보조
        mark: { DEFAULT: '#F9E5BB', soft: '#FAF0DE', ink: '#7A5214' }, // 버터·크림 옐로 — 처방 등록, 확인 필요
        terra: { DEFAULT: '#AB6B50', ink: '#96593F' },                 // 감성 안내 문구
        lav: { DEFAULT: '#EBE2EF', plum: '#95819F', ink: '#6B5878' },  // AI 상담
        med: {
          olive: { soft: '#DCE4C3', ink: '#46552B' },
          terra: { soft: '#F2D7C8', ink: '#86452C' },
          plum: { soft: '#E4D8EC', ink: '#5F4B6E' },
          pine: { soft: '#CDE2DA', ink: '#2C574C' },
          rose: { soft: '#F1D0D6', ink: '#883A4A' },
          cocoa: { soft: '#DFD1BF', ink: '#59442F' },
          berry: { soft: '#E5C9DC', ink: '#74335F' },
          stone: { soft: '#DCDAD3', ink: '#4D4A43' },
        },
        homemed: {
          orange: { DEFAULT: '#AD5A06', soft: '#F8E4CF' },
          violet: { DEFAULT: '#7C4DC4', soft: '#E9DEF4' },
          teal: { DEFAULT: '#0B7575', soft: '#D7ECE9' },
          raspberry: { DEFAULT: '#C2376B', soft: '#F5DDE6' },
          blue: { DEFAULT: '#2F6FB3', soft: '#DBE7F4' },
          mustard: { DEFAULT: '#8A6D00', soft: '#F1E8C8' },
        },
        ok: '#52654C',        // 상태: 복약 완료
        warn: '#98651E',      // 상태: 확인 필요 (surface/paper 위)
        danger: { DEFAULT: '#A3332C', hover: '#862821', soft: '#F8E5E0' }, // 상태: 의료 경고
        // 자녀 프로필 성별 — 남아: 세이지 그린 / 딥 그린, 여아: 웜 베이지 / 테라코타. 기호(♂·♀)와 함께만 써요.
        boy: { soft: '#DEE5D3', ink: '#526548' },
        girl: { soft: '#F2E3D6', ink: '#A07155' },
      },
      fontFamily: {
        sans: ['"IBM Plex Sans KR"', 'system-ui', '-apple-system', 'sans-serif'],
      },
      // Figma 텍스트 규칙: 22px 이상 132%, 17px 이상 140%, 그 외 150% / 20px 이상 -2%, 그 외 -0.5%
      fontSize: {
        12: t(12, '1.5', '0'),
        13: t(13, '1.5', '-0.005em'),
        14: t(14, '1.5', '-0.005em'),
        15: t(15, '1.5', '-0.005em'),
        16: t(16, '1.5', '-0.005em'),
        17: t(17, '1.4', '-0.005em'),
        18: t(18, '1.4', '-0.005em'),
        20: t(20, '1.4', '-0.02em'),
        22: t(22, '1.32', '-0.02em'),
        24: t(24, '1.32', '-0.02em'),
        28: t(28, '1.32', '-0.02em'),
        32: t(32, '1.32', '-0.02em'),
      },
      borderRadius: {
        sm: '8px',   // 세그먼트 안쪽
        md: '10px',  // 입력칸, 아이콘 버튼, 작은 버튼
        lg: '12px',  // 버튼, 안내 배너, 일정 칸
        xl: '16px',  // 패널
        '2xl': '20px', // 화면의 핵심 카드
        pill: '999px',
      },
      spacing: { 13: '52px', 17: '68px' },
      maxWidth: { content: '1200px', screen: '390px', form: '560px', reading: '720px' },
      // card: 화면의 핵심 카드(오늘 먹을 약) / raised: 떠 있는 메뉴 / paper: 처방전 그림
      // 움직임 — 화면 전환 은은한 페이드, 모달 바탕 페이드, 모바일 바텀시트 올라오기, 가운데 모달 살짝 커지기.
      // 크게 움직이지 않게 거리는 12px 이하, 시간은 140~200ms로 맞췄어요.
      keyframes: {
        'notice-in': { from: { opacity: '0', transform: 'translateY(-12px)' }, to: { opacity: '1', transform: 'translateY(0)' } },
        'fade-in': { from: { opacity: '0' }, to: { opacity: '1' } },
        'fade-out': { from: { opacity: '1' }, to: { opacity: '0' } },
        'sheet-in': { from: { opacity: '0.6', transform: 'translateY(24px)' }, to: { opacity: '1', transform: 'translateY(0)' } },
        'sheet-out': { from: { opacity: '1', transform: 'translateY(0)' }, to: { opacity: '0', transform: 'translateY(24px)' } },
        'pop-in': { from: { opacity: '0', transform: 'scale(0.97) translateY(6px)' }, to: { opacity: '1', transform: 'scale(1) translateY(0)' } },
        'pop-out': { from: { opacity: '1', transform: 'scale(1)' }, to: { opacity: '0', transform: 'scale(0.97)' } },
        float: { '0%, 100%': { translate: '0 0' }, '50%': { translate: '0 -9px' } },
      },
      animation: {
        float: 'float 5s ease-in-out infinite', // 첫 화면의 예시 카드
        'notice-in': 'notice-in 200ms ease-out',
        page: 'fade-in 180ms ease-out backwards',
        'fade-in': 'fade-in 200ms ease-out',
        'fade-out': 'fade-out 180ms ease-in forwards',
        'sheet-in': 'sheet-in 220ms cubic-bezier(0.2, 0.8, 0.2, 1)',
        'sheet-out': 'sheet-out 180ms ease-in forwards',
        'pop-in': 'pop-in 200ms cubic-bezier(0.2, 0.8, 0.2, 1)',
        'pop-out': 'pop-out 180ms ease-in forwards',
      },
      // 버튼 누름 피드백(scale)도 색과 함께 부드럽게 바뀌도록 transition-colors·transition에 scale을 더해요.
      transitionProperty: {
        colors: 'color, background-color, border-color, text-decoration-color, fill, stroke, scale',
        DEFAULT: 'color, background-color, border-color, text-decoration-color, fill, stroke, opacity, box-shadow, transform, filter, backdrop-filter, scale',
      },
      boxShadow: {
        // 홈의 주요 카드와 가이드 캐러셀에 써요.
        lift: '0 2px 4px rgba(48, 41, 35, 0.06), 0 8px 20px rgba(48, 41, 35, 0.12)',
        front: '0 2px 4px rgba(48, 41, 35, 0.08), 0 14px 28px rgba(48, 41, 35, 0.18)', // 홈에서 맨 앞에 나온 약 카드
        paper: '0 4px 14px rgba(48, 41, 35, 0.10)',
        card: '0 1px 2px rgba(48, 41, 35, 0.05)',
        popover: '0 2px 6px rgba(48, 41, 35, 0.10), 0 16px 40px rgba(48, 41, 35, 0.26)',
        raised: '0 12px 32px rgba(48, 41, 35, 0.14)',
      },
    },
  },
  plugins: [],
};
