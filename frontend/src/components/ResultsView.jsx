import ScoreRing from './ScoreRing';
import ParameterCard from './ParameterCard';
import ImprovementCard from './ImprovementCard';
import { RotateCcw, TrendingUp, Layers } from 'lucide-react';

/**
 * §0 step 5: Results display — overall score, per-parameter breakdown, top improvements.
 */
export default function ResultsView({ result, onNewSession }) {
  const layer1 = result.parameters.filter(p => p.layer === 1);
  const layer2 = result.parameters.filter(p => p.layer === 2);

  const getScoreLabel = (score) => {
    if (score >= 80) return { text: 'Excellent', color: 'text-emerald-600' };
    if (score >= 60) return { text: 'Good', color: 'text-amber-600' };
    if (score >= 40) return { text: 'Needs Work', color: 'text-orange-600' };
    return { text: 'Weak', color: 'text-red-600' };
  };

  const label = getScoreLabel(result.overall_score);

  return (
    <div className="animate-fade-in-up">
      {/* Overall Score Hero */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-8 mb-8 text-center">
        <h2 className="text-lg font-semibold text-slate-800 mb-1">Your Resume Score</h2>
        <p className="text-sm text-slate-500 mb-6">Based on 10 evaluation parameters</p>
        <ScoreRing score={result.overall_score} size={180} />
        <p className={`mt-4 text-lg font-bold ${label.color}`}>{label.text}</p>
      </div>

      {/* Layer 1 — JD-Agnostic */}
      <div className="mb-8">
        <div className="flex items-center gap-2 mb-4">
          <Layers size={18} className="text-blue-600" />
          <h3 className="text-base font-bold text-slate-800">Resume Quality</h3>
          <span className="text-xs text-slate-400 bg-slate-100 px-2 py-0.5 rounded-full">JD-independent</span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {layer1.map(p => <ParameterCard key={p.id} param={p} />)}
        </div>
      </div>

      {/* Layer 2 — JD-Dependent */}
      <div className="mb-8">
        <div className="flex items-center gap-2 mb-4">
          <Layers size={18} className="text-purple-600" />
          <h3 className="text-base font-bold text-slate-800">JD Fit</h3>
          <span className="text-xs text-slate-400 bg-slate-100 px-2 py-0.5 rounded-full">JD-dependent</span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {layer2.map(p => <ParameterCard key={p.id} param={p} />)}
        </div>
      </div>

      {/* Top 3 Improvements — primary CTA */}
      <div className="mb-8">
        <div className="flex items-center gap-2 mb-4">
          <TrendingUp size={20} className="text-indigo-600" />
          <h3 className="text-lg font-bold text-slate-800">Top 3 Improvements</h3>
        </div>
        <p className="text-sm text-slate-500 mb-4">Focus on these for maximum impact</p>
        <div className="grid gap-4">
          {result.top_improvements.map((imp, i) => (
            <ImprovementCard key={imp.param_id} improvement={imp} index={i} />
          ))}
        </div>
      </div>

      {/* New Session Button */}
      <div className="text-center py-8 border-t border-slate-200">
        <button
          onClick={onNewSession}
          className="inline-flex items-center gap-2 px-6 py-3 bg-slate-800 text-white rounded-xl font-medium hover:bg-slate-700 transition-colors cursor-pointer"
        >
          <RotateCcw size={16} />
          New Session
        </button>
        <p className="text-xs text-slate-400 mt-2">Score a different resume or JD</p>
      </div>
    </div>
  );
}
