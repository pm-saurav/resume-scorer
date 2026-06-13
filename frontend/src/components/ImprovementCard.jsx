import { Lightbulb } from 'lucide-react';

/**
 * Top improvement recommendation card.
 */
export default function ImprovementCard({ improvement, index }) {
  return (
    <div className="bg-gradient-to-br from-indigo-50 to-white border border-indigo-100 rounded-xl p-5 hover:shadow-md transition-shadow">
      <div className="flex items-start gap-3">
        <div className="flex-shrink-0 w-8 h-8 bg-indigo-100 rounded-lg flex items-center justify-center">
          <span className="text-indigo-600 font-bold text-sm">{index + 1}</span>
        </div>
        <div className="flex-1 min-w-0">
          <h4 className="font-semibold text-slate-800 text-sm mb-1">{improvement.title}</h4>
          <p className="text-xs text-slate-600 mb-2">{improvement.why}</p>
          <div className="bg-white border border-indigo-100 rounded-lg p-3 flex items-start gap-2">
            <Lightbulb size={14} className="text-amber-500 flex-shrink-0 mt-0.5" />
            <p className="text-xs text-slate-700 leading-relaxed">{improvement.fix}</p>
          </div>
        </div>
      </div>
    </div>
  );
}
