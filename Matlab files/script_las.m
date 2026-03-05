% Скрипт для оценки фазовых шумов лазеров
% Был создан для рассмотрения двух случаев:
% - сравнение двух волоконных лазеров: F-Las, Koheras и паспортные
% значения для Koheras;
% - сравнение двух ECL-лазеров: E-Las и LD-PD.
% Выборка демодулированного сигнала нарезается на фрагменты длительностью 1
% с, по каждому фрагменту берётся спектр, осуществляется усреднение по
% фрагментам. Для лучшего результата рекомендуется сохранять длинные выборки - по 60 с.
% Результат нормируется на оптическую (!) разность хода лучей в метрах; для
% интерферометра с задержкой 1000 нс она составляет примерно 300 м.
% В дальнейшем скрипт нужно будет переработать для большей универсальности;
% текущая версия является черновой с тесной привязкой к работе с
% конкретными лазерами.

%% Входные параметры
c=299792458; % скорость света в вакууме

fd=250000; % частота дискретизации, Гц
T=1000; % разбаланс интерферометра, нс
L=T*c*10^-9; % полная оптическая (!) разность хода лучей, м

%% Открытие файлов
disp('Load data')
A_Koh1000=bin_open1('Koheras_1000 нс_250 кГц_20.02.2026_9.11.25.bin');
A_Flas1000=bin_open1('F-las_1000 нс_250 кГц_20.02.2026_9.25.12.bin');
% A_Elas1000=bin_open1('E-las_1000 нс_250 кГц_20.02.2026_9.38.36.bin');
% A_LDPD1000=bin_open1('LD PD+Koheron_1000 нс_250 кГц_20.02.2026_10.22.10.bin');

% ВАЖНО: создать массив "cc" с паспортными значениями СПШ
disp('Load done')

%% Расчёт
SS_Koh1000=spd_calc1(A_Koh1000,fd);
SS_Flas1000=spd_calc1(A_Flas1000,fd);
% SS_Elas1000=spd_calc1(A_Elas1000,fd);
% SS_LDPD1000=spd_calc1(A_LDPD1000,fd);

f=0:fd/2;
disp('Calc done')

%% График СПШ
figure('Position',[1464,145,927,568]);
ax=axes('Position',[0.10,0.11,0.85,0.815]);

semilogx(ax,f,20*log10(SS_Flas1000(1:fd/2+1)/L),'LineWidth',2);hold on
semilogx(ax,f,20*log10(SS_Koh1000(1:fd/2+1)/L),'LineWidth',2);hold on
%semilogx(ax,cc(:,1),cc(:,2),'LineWidth',4);hold on

leg_str={'F-Las','Koheras (изм.)','Koheras (паспорт)'}; % легенда

% semilogx(ax,f,20*log10(SS_Elas1000(1:fd/2+1)/L),'LineWidth',2);hold on
% semilogx(ax,f,20*log10(SS_LDPD1000(1:fd/2+1)/L),'LineWidth',2);hold on
% 
% leg_str={'E-Las','LD-PD'}; % легенда

hold off

% параметры графика (размеры, подписи и т.д.); не трогать
ax.YGrid= 'on';
ax.XGrid='on';
ax.GridAlpha=0.5;
ax.XLim=([1 fd/2+1]);
%ax.YMinorGrid='on';
ax.FontName='Times New Roman';
ax.FontSize=12;
ax.XLabel.String='Частота, Гц';
ax.YLabel.String='СПШ, дБ отн. рад/\surdГц';
ax.YLabel.HorizontalAlignment='center';
ax.YLabel.VerticalAlignment='bottom';
ax.XLabel.FontName='Times New Roman';
ax.XLabel.FontSize=16;
ax.YLabel.FontName='Times New Roman';
ax.YLabel.FontSize=16;
A_leg=legend;
A_leg.String=leg_str;
A_leg.FontName='Times New Roman';
A_leg.FontSize=14;

%% =============================================================================
function [A] = bin_open1(filename)
file_name=char(filename);
fileID = fopen(file_name);
A = fread(fileID,'double');
fclose(fileID);
end

function [SS] = spd_calc1(A,fd)
M=length(A);
NN=floor(M/fd);
S=zeros(fd,NN);
for k=1:60
S(:,k)=abs(fft(detrend(A(1+(0:fd-1)+fd*(k-1),1)))/fd).^2;
end
SS=sqrt(2*mean(S,2));
end