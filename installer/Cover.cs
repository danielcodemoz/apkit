using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.Windows.Forms;

// Vector artwork rendered at the actual width of the wizard, including high DPI.
sealed class Cover : Panel {
    public Cover() { DoubleBuffered = true; ResizeRedraw = true; }
    protected override void OnPaint(PaintEventArgs e) {
        if (Width == 0 || Height == 0) return;
        var g = e.Graphics;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
        using (var bg = new LinearGradientBrush(ClientRectangle, Color.FromArgb(9,96,82), Color.FromArgb(2,43,42), 75f))
            g.FillRectangle(bg, ClientRectangle);
        g.ScaleTransform(Width/202f, Height/416f);
        using (var line = new Pen(Color.FromArgb(64,98,209,177), .8f)) {
            for (int i=0; i<16; ++i)
                g.DrawBezier(line, -12, 227+i*6, 65, 226+i*2, 136, 347+i*4, 225, 254+i*3);
        }
        Face(g, "#FFBC17", 27,64, 69,85, 69,133, 27,111);
        Face(g, "#EA8506", 69,85, 111,64, 111,111, 69,133);
        Face(g, "#FFDE49", 27,64, 69,42, 111,64, 69,86);
        Face(g, "#FFF1A4", 44,55, 54,50, 96,72, 86,77);
        Face(g, "#FFBD3D", 86,77, 96,72, 96,89, 86,94);
        using (var title = new Font("Segoe UI", 40, FontStyle.Bold, GraphicsUnit.Pixel))
        using (var caps = new Font("Segoe UI", 12, FontStyle.Bold, GraphicsUnit.Pixel))
        using (var brand = new Font("Segoe UI", 15, FontStyle.Regular, GraphicsUnit.Pixel)) {
            g.DrawString("APKit", title, Brushes.White, 22, 146);
            g.DrawString("WINDOWS   /   x64", caps, Brushes.Gold, 26, 206);
            g.DrawString("DanielPro", brand, Brushes.White, 25, 366);
        }
    }
    static void Face(Graphics g, string color, params int[] xy) {
        var points = new Point[xy.Length/2];
        for (int i=0; i<points.Length; ++i) points[i]=new Point(xy[i*2],xy[i*2+1]);
        using (var brush = new SolidBrush(ColorTranslator.FromHtml(color))) g.FillPolygon(brush, points);
    }
}
