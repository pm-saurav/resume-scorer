import { useState, useRef } from 'react';
import { Upload, FileText, X, CheckCircle } from 'lucide-react';

/**
 * PDF file upload with drag-and-drop, validation, and visual feedback.
 */
export default function FileUpload({ file, onFileChange, disabled }) {
  const [dragOver, setDragOver] = useState(false);
  const inputRef = useRef(null);

  const handleDrop = (e) => {
    e.preventDefault();
    setDragOver(false);
    if (disabled) return;
    const dropped = e.dataTransfer.files[0];
    if (dropped) onFileChange(dropped);
  };

  const handleDragOver = (e) => {
    e.preventDefault();
    if (!disabled) setDragOver(true);
  };

  const handleDragLeave = () => setDragOver(false);

  const handleClick = () => {
    if (!disabled) inputRef.current?.click();
  };

  const handleInputChange = (e) => {
    const selected = e.target.files[0];
    if (selected) onFileChange(selected);
    // Reset so user can re-select the same file
    e.target.value = '';
  };

  const removeFile = (e) => {
    e.stopPropagation();
    onFileChange(null);
  };

  if (file) {
    return (
      <div className="border-2 border-emerald-200 bg-emerald-50 rounded-xl p-5 flex items-center gap-4">
        <div className="w-10 h-10 bg-emerald-100 rounded-lg flex items-center justify-center">
          <CheckCircle size={20} className="text-emerald-600" />
        </div>
        <div className="flex-1 min-w-0">
          <p className="font-medium text-slate-800 text-sm truncate">{file.name}</p>
          <p className="text-xs text-slate-500">{(file.size / 1024).toFixed(1)} KB</p>
        </div>
        {!disabled && (
          <button onClick={removeFile} className="p-1.5 hover:bg-emerald-100 rounded-lg transition-colors cursor-pointer">
            <X size={16} className="text-slate-400" />
          </button>
        )}
      </div>
    );
  }

  return (
    <div
      onDrop={handleDrop}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onClick={handleClick}
      className={`
        border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition-all
        ${dragOver ? 'border-indigo-400 bg-indigo-50' : 'border-slate-300 hover:border-indigo-300 hover:bg-slate-50'}
        ${disabled ? 'opacity-50 cursor-not-allowed' : ''}
      `}
    >
      <input
        ref={inputRef}
        type="file"
        accept=".pdf"
        onChange={handleInputChange}
        className="hidden"
        disabled={disabled}
      />
      <Upload size={32} className="mx-auto mb-3 text-slate-400" />
      <p className="font-medium text-slate-700 text-sm">Drop your resume PDF here</p>
      <p className="text-xs text-slate-500 mt-1">or click to browse (PDF only, max 10 MB)</p>
    </div>
  );
}
