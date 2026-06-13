/**
 * §0 step 4: Multi-second scoring loader.
 */
export default function Loader() {
  return (
    <div className="flex flex-col items-center justify-center py-20">
      <div className="relative">
        <div className="w-16 h-16 border-4 border-slate-200 rounded-full" />
        <div className="absolute top-0 left-0 w-16 h-16 border-4 border-indigo-500 rounded-full border-t-transparent animate-spin" />
      </div>
      <h3 className="mt-6 text-lg font-semibold text-slate-800">Analyzing your resume...</h3>
      <p className="mt-2 text-sm text-slate-500 max-w-sm text-center">
        Parsing your PDF, evaluating 10 scoring parameters, and generating improvement suggestions. This may take 15-30 seconds.
      </p>
      <div className="mt-6 flex gap-1.5">
        {[0, 1, 2].map(i => (
          <div
            key={i}
            className="w-2 h-2 bg-indigo-400 rounded-full animate-bounce"
            style={{ animationDelay: `${i * 0.15}s` }}
          />
        ))}
      </div>
    </div>
  );
}
