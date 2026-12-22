import React from 'react';
import { Link } from 'react-router-dom';
import { GraduationCap } from 'lucide-react';

export const Footer: React.FC = () => {
  return (
    <footer className="bg-navy-950 text-slate-300 border-t border-navy-800">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 grid grid-cols-1 md:grid-cols-3 gap-8">
        <div>
          <div className="flex items-center gap-2.5 mb-3">
            <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-royal-600 to-accentPurple-600 flex items-center justify-center">
              <GraduationCap className="w-5 h-5 text-white" />
            </div>
            <div>
              <div className="text-white font-extrabold tracking-wide">JNANASIRI</div>
              <div className="text-xs text-skyLight-400">Quality Education – Bright Future</div>
            </div>
          </div>
          <p className="text-sm text-slate-400 leading-relaxed">
            Dedicated academic excellence for 8th, 9th &amp; 10th Standard students in both Kannada and English Medium with 10+ years of trusted teaching experience.
          </p>
        </div>

        <div>
          <h4 className="text-white font-semibold mb-3">Academics</h4>
          <ul className="space-y-1.5 text-sm text-slate-400">
            <li>8th Standard – Kannada &amp; English Medium</li>
            <li>9th Standard – Kannada &amp; English Medium</li>
            <li>10th Standard – Kannada &amp; English Medium</li>
            <li>75% Minimum Attendance Monitoring</li>
          </ul>
        </div>

        <div>
          <h4 className="text-white font-semibold mb-3">Student Links</h4>
          <ul className="space-y-1.5 text-sm">
            <li><Link to="/" className="text-slate-300 hover:text-white">Home</Link></li>
            <li><Link to="/register" className="text-skyLight-400 hover:underline">Student Registration</Link></li>
            <li><Link to="/student/login" className="text-slate-300 hover:text-white">Student Login</Link></li>
          </ul>
        </div>
      </div>
      <div className="border-t border-navy-800 py-4 text-center text-xs text-slate-500">
        © {new Date().getFullYear()} JNANASIRI Tuition Management System. All rights reserved.
      </div>
    </footer>
  );
};
