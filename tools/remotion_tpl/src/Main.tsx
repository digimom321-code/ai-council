import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
export const Main: React.FC = () => {
  const f = useCurrentFrame();
  const o = interpolate(f, [0, 20], [0, 1], {extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill style={{background: '#1C2423', alignItems: 'center', justifyContent: 'center'}}>
      <div style={{opacity: o, color: '#F0EBE1', fontSize: 96, fontFamily: 'Malgun Gothic, sans-serif'}}>實錄</div>
    </AbsoluteFill>
  );
};
