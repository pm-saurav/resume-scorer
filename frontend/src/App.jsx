import { useState } from 'react';
import { FileText, AlertTriangle } from 'lucide-react';
import FileUpload from './components/FileUpload';
import Loader from './components/Loader';
import ResultsView from './components/ResultsView';

const JD_MIN_CHARS = 200;
const JD_MAX_CHARS = 15000;

function App() {
  // §0 flow state
  const [step, setStep] = useState('input'); // input | loading | results | error
  const [file, setFile] = useState(null);
  const [jd, setJd] = useState('');
  const [fileError, setFileError] = useState('');
  const [jdWarning, setJdWarning] = useState('');
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');

  const handleFileChange = (f) => {
    setFileError('');
    if (!f) {
      setFile(null);
      return;
    }
    if (!f.name.toLowerCase().endsWith('.pdf')) {
      setFileError('PDF only.');
      return;
    }
    if (f.size > 10 * 1024 * 1024) {
      setFileError('File too large (max 10 MB).');
      return;
    }
    setFile(f);
  };

  const handleJdChange = (e) => {
    const text = e.target.value;
    if (text.length > JD_MAX_CHARS) return; // hard max
    setJd(text);
    if (text.length > 0 && text.length < JD_MIN_CHARS) {
      setJdWarning('This JD looks short — scores for JD-dependent parameters may be unreliable.');
    } else {
      setJdWarning('');
    }
  };

  const canSubmit = file && jd.trim().length > 0 && step === 'input';

  const handleAnalyze = async () => {
    if (!canSubmit) return;
    setStep('loading');
    setError('');

    try {
      const formData = new FormData();
      formData.append('resume', file);
      formData.append('jd', jd.trim());

      const res = await fetch('/api/analyze', {
        method: 'POST',
        body: formData,
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || 'Something went wrong while analyzing your resume.');
      }

      const data = await res.json();
      setResult(data);
      setStep('results');
    } catch (err) {
      setError(err.message || 'Something went wrong while analyzing your resume. Please start a new session and try again.');
      setStep('error');
    }
  };

  const handleNewSession = () => {
    setStep('input');
    setFile(null);
    setJd('');
    setFileError('');
    setJdWarning('');
    setResult(null);
    setError('');
  };

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-50 to-white">
      {/* Header */}
      <header className="border-b border-slate-200 bg-white/80 backdrop-blur-sm sticky top-0 z-10">
        <div className="max-w-3xl mx-auto px-6 py-4 flex items-center gap-3">
          <div className="w-9 h-9 bg-indigo-600 rounded-lg flex items-center justify-center">
            <FileText size={18} className="text-white" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-slate-800 leading-tight">Resume Scorer</h1>
            <p className="text-xs text-slate-500">Score your resume against any job description</p>
          </div>
        </div>
      </header>

      <main className="max-w-3xl mx-auto px-6 py-8">
        {/* Input Step */}
        {step === 'input' && (
          <div className="animate-fade-in-up">
            {/* Step 1: Upload Resume */}
            <div className="mb-8">
              <div className="flex items-center gap-2 mb-3">
                <span className="w-6 h-6 bg-indigo-100 text-indigo-700 rounded-full flex items-center justify-center text-xs font-bold">1</span>
                <h2 className="text-sm font-semibold text-slate-800">Upload your resume</h2>
              </div>
              <FileUpload file={file} onFileChange={handleFileChange} disabled={false} />
              {fileError && (
                <p className="mt-2 text-sm text-red-600 flex items-center gap-1.5">
                  <AlertTriangle size={14} /> {fileError}
                </p>
              )}
            </div>

            {/* Step 2: Paste JD — enabled only after file upload */}
            <div className={`mb-8 transition-opacity ${file ? 'opacity-100' : 'opacity-40 pointer-events-none'}`}>
              <div className="flex items-center gap-2 mb-3">
                <span className="w-6 h-6 bg-indigo-100 text-indigo-700 rounded-full flex items-center justify-center text-xs font-bold">2</span>
                <h2 className="text-sm font-semibold text-slate-800">Paste the job description</h2>
              </div>
              <textarea
                value={jd}
                onChange={handleJdChange}
                disabled={!file}
                placeholder="Paste the full job description here..."
                className="w-full h-48 px-4 py-3 border border-slate-300 rounded-xl text-sm text-slate-800 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent resize-y disabled:bg-slate-50 disabled:cursor-not-allowed"
              />
              <div className="flex justify-between mt-1.5">
                <div>
                  {jdWarning && (
                    <p className="text-xs text-amber-600 flex items-center gap-1">
                      <AlertTriangle size={12} /> {jdWarning}
                    </p>
                  )}
                </div>
                <span className="text-xs text-slate-400">{jd.length.toLocaleString()} / {JD_MAX_CHARS.toLocaleString()}</span>
              </div>
            </div>

            {/* Step 3: Analyze CTA */}
            <button
              onClick={handleAnalyze}
              disabled={!canSubmit}
              className="w-full py-3.5 bg-indigo-600 text-white rounded-xl font-semibold text-sm hover:bg-indigo-700 disabled:bg-slate-300 disabled:cursor-not-allowed transition-colors cursor-pointer"
            >
              Analyze Resume
            </button>
          </div>
        )}

        {/* Loading Step */}
        {step === 'loading' && <Loader />}

        {/* Results Step */}
        {step === 'results' && result && (
          <ResultsView result={result} onNewSession={handleNewSession} />
        )}

        {/* Error Step */}
        {step === 'error' && (
          <div className="text-center py-16 animate-fade-in-up">
            <div className="w-16 h-16 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-4">
              <AlertTriangle size={28} className="text-red-500" />
            </div>
            <h3 className="text-lg font-semibold text-slate-800 mb-2">Analysis Failed</h3>
            <p className="text-sm text-slate-600 mb-6 max-w-md mx-auto">{error}</p>
            <button
              onClick={handleNewSession}
              className="px-6 py-3 bg-slate-800 text-white rounded-xl font-medium hover:bg-slate-700 transition-colors cursor-pointer"
            >
              New Session
            </button>
          </div>
        )}
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-100 py-6 text-center">
        <p className="text-xs text-slate-400">
          Your resume and JD are processed in-memory only and never stored.
        </p>
      </footer>
    </div>
  );
}

export default App;
