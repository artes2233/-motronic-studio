"""Second exact Zero Cal probe tape at +20/+20 C."""
stages=((48,0),(28,130),(40,220),(50,380),(40,600),(120,840))
print(''.join(f'1 {rpm*1000} 126 100 811 360 728 728\n'*n for n,rpm in stages)+'0 0 0 0 0 0 0 0\n',end='')
