/**
 * Animated circular score display (overall score out of 100).
 */
export default function ScoreRing({ score, size = 160 }) {
  const radius = 45;
  const circumference = 2 * Math.PI * radius;
  const progress = (score / 100) * circumference;
  const offset = circumference - progress;

  const getColor = (s) => {
    if (s >= 75) return '#10B981'; // green
    if (s >= 50) return '#F59E0B'; // amber
    if (s >= 25) return '#F97316'; // orange
    return '#EF4444'; // red
  };

  const color = getColor(score);

  return (
    <div className="flex flex-col items-center gap-2">
      <svg width={size} height={size} viewBox="0 0 100 100">
        {/* Background circle */}
        <circle
          cx="50" cy="50" r={radius}
          fill="none" stroke="#E2E8F0" strokeWidth="8"
        />
        {/* Progress circle */}
        <circle
          cx="50" cy="50" r={radius}
          fill="none" stroke={color} strokeWidth="8"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          className="score-ring-animate"
          transform="rotate(-90 50 50)"
          style={{ transition: 'stroke-dashoffset 1.5s ease-out' }}
        />
        {/* Score text */}
        <text x="50" y="46" textAnchor="middle" className="text-3xl font-bold" fill={color} fontSize="28">
          {score}
        </text>
        <text x="50" y="62" textAnchor="middle" fill="#94A3B8" fontSize="11">
          out of 100
        </text>
      </svg>
    </div>
  );
}
