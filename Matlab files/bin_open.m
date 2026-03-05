function [A] = bin_open(filename, num_ch)
% открывашка для файлов .bin с интеррогатора
% также производит демультиплексирование сигналов (исходно данные с разных каналов пишутся друг за другом)

% открываем файл данных
file_name=char(filename);
fileID = fopen(file_name);
bsam = fread(fileID,'double');
%bsam = bsam.*2*pi/2^20;
A=bsam;
% A=zeros(length(bsam)/num_ch,num_ch);
% A=reshape(bsam,size(A'))';
fclose(fileID );

end

