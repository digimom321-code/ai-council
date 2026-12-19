import React from 'react';
import {Composition} from 'remotion';
import {Main} from './Main';
// 합의부 5Q 최소 틀 — 좌석은 Main.tsx 만 고쳐 출품한다(길이·크기는 아래 값).
export const Root: React.FC = () => (
  <Composition id="Main" component={Main} durationInFrames={60} fps={30} width={1080} height={1080} />
);
