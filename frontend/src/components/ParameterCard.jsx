/**
 * Individual parameter score card with visual indicator.
 */
export default function ParameterCard({ param }) {
  const getBarColor = (score) => {
    if (score >= 8) return 'bg-emerald-500';
    if (score >= 6) return 'bg-amber-400';
    if (score >= 4) return 'bg-orange-400';
    return 'bg-red-500';
  };

  const getTextColor = (score) => {
    if (score >= 8) return 'text-emerald-600';
    if (score >= 6) return 'text-amber-600';
    if (score >= 4) return 'text-orange-600';
    return 'text-red-600';
  };

  const getMethodBadge = (method) => {
    const styles = {
      deterministic: 'bg-blue-50 text-blue-700 border-blue-200',
      hybrid: 'bg-purple-50 text-purple-700 border-purple-200',
      llm: 'bg-amber-50 text-amber-700 border-amber-200',
    };
    return styles[method] || styles.deterministic;
  };

  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 hover:shadow-md transition-shadow">
      <div className="flex items-start justify-between mb-3">
        <div className="flex-1 min-w-0">
          <h4 className="font-semibold text-slate-800 text-sm">{param.label}</h4>
          <span className={`inline-block mt-1 text-[10px] font-medium px-2 py-0.5 rounded-full border ${getMethodBadge(param.method)}`}>
            {param.method}
          </span>
        </div>
        <div className={`text-2xl font-bold ${getTextColor(param.score)} ml-3 tabular-nums`}>
          {param.score}<span className="text-sm font-normal text-slate-400">/10</span>
        </div>
      </div>

      {/* Score bar */}
      <div className="h-2 bg-slate-100 rounded-full overflow-hidden mb-3">
        <div
          className={`h-full rounded-full ${getBarColor(param.score)} transition-all duration-1000 ease-out`}
          style={{ width: `${param.score * 10}%` }}
        />
      </div>

      <p className="text-xs text-slate-600 leading-relaxed">{param.justification}</p>
    </div>
  );
}
